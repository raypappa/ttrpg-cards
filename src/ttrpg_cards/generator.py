"""Generate spell card LaTeX files from 5etools data."""

from __future__ import annotations

import os
import re
from typing import Optional

from .data_loader import (
    load_spells,
    filter_spells,
    load_feats,
    filter_feats,
    load_class_features,
    filter_class_features,
    load_racial_features,
    filter_racial_features,
)
from .models import (
    CardSize,
    CardType,
    CardSlot,
    Components,
    ListEntry,
    Range,
    ScalingLevelDice,
    Spell,
    TextEntry,
    Feat,
    ClassFeature,
    RacialFeature,
    Entry,
)
from .renderer.layout import pick_font_size, baselineskip_for
from .text import strip_5etools_tags, effective_char_count
from .config import CardConfig, resolve_card_config
from .feat_utils import (
    flatten_feat_entries,
    format_prerequisite,
    format_ability,
    SOURCE_NAMES,
)
from .renderer import render_document, write_pdf


# Cards per page for layout generation
_CARDS_PER_PAGE = {CardSize.MTG: 8, CardSize.THREE_BY_FIVE: 4}


def _chunk(lst: list, size: int) -> list[list]:
    """Split a list into chunks of the given size."""
    return [lst[i : i + size] for i in range(0, len(lst), size)]


def _compile_time_pattern() -> re.Pattern:  # type: ignore[type-arg]
    return re.compile(
        r"^(\d+)\s+(second|minute|hour|turn|rounds?|action|bonus action|reaction|special)$",
        re.I,
    )


def _parse_time(time_str: str) -> tuple[int, str]:
    """Parse a casting time string like '1 action' or 'bonus action' into (number, unit)."""
    m = _compile_time_pattern().match(time_str.strip())
    if m:
        return int(m.group(1)), m.group(2).lower()
    lower = time_str.strip().lower()
    if "bonus" in lower:
        return 1, "bonus action"
    if "reaction" in lower:
        return 1, "reaction"
    if "special" in lower:
        return 1, "special"
    if "minute" in lower:
        return 1, "minute"
    return 1, "action"


def _clean_entry_text(text: str) -> str:
    """Strip 5etools tags, collapse whitespace."""
    cleaned = strip_5etools_tags(text)
    return re.sub(r"\s+", " ", cleaned).strip()


def _entries_text(entries: list[Entry]) -> str:
    """Join all entry text into one string for font/layout estimation."""
    parts: list[str] = []
    for e in entries:
        if isinstance(e, TextEntry):
            parts.append(e.text)
        elif isinstance(e, ListEntry):
            parts.extend(e.items)
    return "  ".join(parts)


def _entry_text(entry: Entry) -> str:
    """Get all text content from an entry for string matching."""
    if isinstance(entry, TextEntry):
        return entry.text
    if isinstance(entry, ListEntry):
        return " ".join(entry.items)
    return ""


def _entries_char_count(entries: list[Entry]) -> float:
    """Measure effective rendered width of a list of entries."""
    return effective_char_count(_entries_text(entries))


def _split_entries(
    entries: list[Entry],
    size: CardSize,
    card_type: CardType,
    has_material: bool = False,
    has_prereq: bool = False,
    has_ability: bool = False,
    material_text: str = "",
    forced_split_strings: list[str] | None = None,
) -> list[list[Entry]]:
    """Split entries into card-sized chunks, splitting within entries as needed.

    TextEntry can be split at a word boundary; ListEntry can be split at an
    item boundary; individual list items are atomic.

    Parameters
    ----------
    forced_split_strings
        Substring matches against all entry text.  The matched entry becomes
        the **last** entry on its card, and a new card starts with the
        remaining entries.  Entries are matched in the order given; each
        string is consumed by the first entry (from the start) that contains
        it.

    Returns a list of entry sublists, each fitting within one card at the
    smallest supported font size.
    """
    from .renderer.layout import entries_fit as _entries_fit, FONT_CANDIDATES as _FC
    from .renderer.layout import available_entries_height as _avail_h
    from .renderer.layout import chars_per_line as _cpl
    from .renderer.layout import estimate_lines as _est_lines

    fp, lp = _FC[-1]  # minimum font size

    def _fits(chunk: list[Entry]) -> bool:
        return _entries_fit(
            _entries_text(chunk),
            size=size,
            card_type=card_type,
            has_material=has_material,
            has_prereq=has_prereq,
            has_ability=has_ability,
            n_paragraphs=sum(1 for e in chunk if isinstance(e, TextEntry)),
            n_list_items=sum(len(e.items) for e in chunk if isinstance(e, ListEntry)),
            material_text=material_text,
        )

    def _remaining_lines(chunk: list[Entry]) -> float:
        """Estimated lines still available in the card at min font."""
        if not chunk:
            return 0.0
        avail = _avail_h(
            size, card_type, has_material, has_prereq, has_ability, material_text
        )
        used_lines = _est_lines(
            _entries_text(chunk),
            fp,
            lp,
            size,
            n_paragraphs=sum(1 for e in chunk if isinstance(e, TextEntry)),
            n_list_items=sum(len(e.items) for e in chunk if isinstance(e, ListEntry)),
        )
        used_mm = used_lines * lp / 72 * 25.4
        return max(0.0, (avail - used_mm) / (lp / 72 * 25.4))

    if _fits(entries):
        return [entries]

    # ── Forced splits via substring matching ──
    if forced_split_strings:
        groups: list[list[Entry]] = []
        remaining = list(forced_split_strings)
        start = 0
        for i, entry in enumerate(entries):
            if not remaining:
                break
            if remaining[0] in _entry_text(entry):
                groups.append(entries[start : i + 1])
                start = i + 1
                remaining.pop(0)
        if start < len(entries):
            groups.append(entries[start:])

        result: list[list[Entry]] = []
        for group in groups:
            result.extend(
                _split_entries(
                    group,
                    size=size,
                    card_type=card_type,
                    has_material=has_material,
                    has_prereq=has_prereq,
                    has_ability=has_ability,
                    material_text=material_text,
                )
            )
        return result

    # ── Original auto-split logic ──
    chunks: list[list[Entry]] = []
    current: list[Entry] = []
    i = 0
    while i < len(entries):
        entry = entries[i]
        candidate = current + [entry]

        if _fits(candidate):
            current = candidate
            i += 1
            continue

        # Entry doesn't fit in the current card — split it
        if isinstance(entry, TextEntry):
            remaining = _remaining_lines(current)
            cpl = _cpl(size, fp)
            avail_chars = max(1.0, remaining * cpl)
            # Binary search for the split point
            lo, hi = 0, len(entry.text)
            while lo < hi:
                mid = (lo + hi + 1) // 2
                test_text = entry.text[:mid]
                test_par = sum(1 for e in current if isinstance(e, TextEntry)) + 1
                test_li = sum(len(e.items) for e in current if isinstance(e, ListEntry))
                test_lines = _est_lines(
                    _entries_text(current) + " " + test_text,
                    fp,
                    lp,
                    size,
                    n_paragraphs=test_par,
                    n_list_items=test_li,
                )
                test_mm = test_lines * lp / 72 * 25.4
                if test_mm <= _avail_h(
                    size,
                    card_type,
                    has_material,
                    has_prereq,
                    has_ability,
                    material_text,
                ):
                    lo = mid
                else:
                    hi = mid - 1
            split_at = lo
            # Find nearest word boundary going backward
            if split_at > 0 and split_at < len(entry.text):
                pos = split_at
                while (
                    pos > split_at - 40
                    and pos > 0
                    and entry.text[pos] not in (" ", "\n")
                ):
                    pos -= 1
                if pos > 0:
                    split_at = pos
            if split_at <= 0:
                split_at = max(1, int(avail_chars * 0.8))

            first = entry.text[:split_at].rstrip()
            rest = entry.text[split_at:].lstrip()

            # Don't split off a tiny fragment — ugly break isn't worth it
            MIN_SPLIT = 100
            if first and len(first) >= MIN_SPLIT and rest and len(rest) >= MIN_SPLIT:
                if current:
                    chunks.append(current + [TextEntry(text=first)])
                else:
                    chunks.append([TextEntry(text=first)])
                current = [TextEntry(text=rest)]
            else:
                if current:
                    chunks.append(current)
                current = [entry]
                i += 1
                continue

        elif isinstance(entry, ListEntry):
            remaining = _remaining_lines(current)
            cpl = _cpl(size, fp)
            avail_chars = max(1.0, remaining * cpl)

            items = entry.items
            split_idx = 0
            char_total = 0.0
            for item in items:
                item_chars = effective_char_count(item)
                if split_idx > 0 and char_total + item_chars > avail_chars:
                    break
                char_total += item_chars
                split_idx += 1
            if split_idx <= 0:
                split_idx = 1

            first_items = items[:split_idx]
            rest_items = items[split_idx:]

            # Don't split off too few items — avoid a card with barely any content
            MIN_ITEMS = 3
            if (
                first_items
                and len(first_items) >= MIN_ITEMS
                and rest_items
                and len(rest_items) >= MIN_ITEMS
            ):
                if current:
                    chunks.append(current + [ListEntry(items=first_items)])
                else:
                    chunks.append([ListEntry(items=first_items)])
                current = [ListEntry(items=rest_items)]
            else:
                if current:
                    chunks.append(current)
                current = [entry]
                i += 1
                continue

        else:
            if current:
                chunks.append(current)
            current = [entry]

        i += 1

    if current and _fits(current):
        chunks.append(current)
    elif current:
        # Last chunk doesn't fit at min font — shouldn't happen,
        # but try appending anyway
        chunks.append(current)

    return chunks if chunks else [entries]


def _make_continuation_entries(
    chunks: list[list[Entry]], name: str
) -> list[tuple[str, list[Entry]]]:
    """Tag each chunk with a [N/total] suffix on the name."""
    total = len(chunks)
    if total == 1:
        return [(name, chunks[0])]
    return [(f"{name} [{i}/{total}]", chunk) for i, chunk in enumerate(chunks, 1)]


def _spell_to_model(raw: dict) -> Spell:  # type: ignore[type-arg]
    """Convert a raw 5etools spell dict to a Spell model."""
    time_list = raw.get("time", [])
    time_models = []
    for t in time_list:
        if isinstance(t, dict):
            time_models.append(
                {"number": t.get("number", 1), "unit": t.get("unit", "action")}
            )

    if not time_models:
        raw_time = raw.get("time_raw", "1 action")
        num, unit = _parse_time(raw_time)
        time_models.append({"number": num, "unit": unit})

    range_data = raw.get("range", {})
    range_model: dict = {"type": "point"}  # type: ignore[type-arg]
    if isinstance(range_data, dict):
        range_model["type"] = range_data.get("type", "point")
        dist = range_data.get("distance", {})
        if isinstance(dist, dict):
            range_model["distance"] = {
                "type": dist.get("type", "feet"),
                "amount": dist.get("amount", None),
            }
        elif isinstance(dist, (int, float)):
            range_model["distance"] = {"type": "feet", "amount": dist}
        elif isinstance(dist, str):
            range_model["distance"] = {"type": "self", "amount": dist}

    duration_list = raw.get("duration", [])
    duration_models = []
    for d in duration_list:
        if isinstance(d, dict):
            inner: dict = {}  # type: ignore[type-arg]
            if "type" in d:
                inner["type"] = d["type"]
            if "value" in d:
                inner["value"] = d["value"]
            if "unit" in d:
                inner["unit"] = d["unit"]
            if "duration" in d and isinstance(d["duration"], dict):
                nested = d["duration"]
                if "type" not in inner:
                    inner["type"] = "timed"
                if "value" not in inner:
                    inner["value"] = nested.get("amount")
                if "unit" not in inner:
                    inner["unit"] = nested.get("type")
            if (
                "duration" in d
                and not isinstance(d["duration"], dict)
                and "type" not in inner
            ):
                inner["type"] = "timed"
                inner["value"] = None
                inner["unit"] = str(d["duration"])
            duration_models.append(inner)
        elif isinstance(d, str):
            duration_models.append({"type": "special", "value": None, "unit": None})

    if not duration_models:
        duration_models.append({"type": "instant", "value": None, "unit": None})

    comp_data = raw.get("components", {})
    components_model: dict = {"v": False, "s": False, "m": False}  # type: ignore[type-arg]
    if isinstance(comp_data, dict):
        components_model["v"] = bool(comp_data.get("v"))
        components_model["s"] = bool(comp_data.get("s"))
        m_val = comp_data.get("m")
        if isinstance(m_val, dict):
            components_model["m"] = m_val.get("text", "material")
        elif isinstance(m_val, str):
            components_model["m"] = m_val if m_val != "false" else False
        else:
            components_model["m"] = bool(m_val)

    meta = raw.get("meta", {})

    raw_entries = raw.get("entries", [])
    entries: list[TextEntry | ListEntry] = []
    for entry in raw_entries:
        if isinstance(entry, dict) and entry.get("type") == "list":
            items = [
                _clean_entry_text(item)
                for item in entry.get("items", [])
                if isinstance(item, str)
            ]
            if items:
                entries.append(ListEntry(items=items))
        elif isinstance(entry, str):
            entries.append(TextEntry(text=_clean_entry_text(entry)))

    components_obj = Components(**components_model)
    range_obj = Range(**range_model)

    sd = raw.get("scalingLevelDice")
    if isinstance(sd, dict):
        sd = [sd]
    elif not isinstance(sd, list):
        sd = None
    scaling_level_dice = [ScalingLevelDice(**s) for s in sd] if sd else None

    return Spell(
        name=raw.get("name", "Unknown Spell"),
        source=raw.get("source", ""),
        page=raw.get("page", 0),
        srd=bool(raw.get("srd")),
        basicRules=bool(raw.get("basicRules")),
        level=raw.get("level", 0),
        school=raw.get("school", "?"),
        time=[t for t in time_models],
        range=range_obj,
        components=components_obj,
        duration=[d for d in duration_models],
        entries=entries,
        scalingLevelDice=scaling_level_dice,
        damageInflict=raw.get("damageInflict"),
        savingThrow=raw.get("savingThrow"),
        miscTags=raw.get("miscTags"),
        areaTags=raw.get("areaTags"),
        meta=meta,
    )


def _output_stem(
    output_dir: str,
    source: Optional[str],
    spell_class: Optional[str],
    size: Optional[CardSize] = None,
    prefix: str = "",
) -> str:
    """Derive output file stem (no extension) from filters."""
    parts = []
    if prefix:
        parts.append(prefix)
    if source:
        parts.append(source.lower())
    if spell_class:
        parts.append(spell_class.lower().replace(" ", "_"))
    if size is not None:
        parts.append(size.value)
    name = "_".join(parts) if parts else "spells"
    return os.path.join(output_dir, name)


def _slots_for_spell(
    sp: Spell,
    size: CardSize,
    card_config: CardConfig | None = None,
) -> list[CardSlot]:
    """Convert a Spell model to one or more CardSlots, splitting on overflow."""
    m_val = sp.components.m
    m_text = m_val if isinstance(m_val, str) and m_val not in ("", "false") else ""
    has_material = bool(m_text)
    card_type = CardType.SPELL_WITH_MATERIAL if has_material else CardType.SPELL
    source_name = SOURCE_NAMES.get(sp.source, sp.source)
    level_str = "Cantrip" if sp.level == 0 else f"Level {sp.level}"

    n_paragraphs = sum(1 for e in sp.entries if isinstance(e, TextEntry))
    n_list_items = sum(len(e.items) for e in sp.entries if isinstance(e, ListEntry))

    # Font size: override (CLI > per-card > defaults) or dynamic
    if card_config and card_config.font_size is not None:
        font_pt = card_config.font_size
        baseline_pt = baselineskip_for(font_pt)
    else:
        font_pt, baseline_pt = pick_font_size(
            _entries_text(sp.entries),
            size=size,
            card_type=card_type,
            has_material=has_material,
            n_paragraphs=n_paragraphs,
            n_list_items=n_list_items,
            material_text=m_text,
        )

    forced_split_strings = card_config.split_after if card_config else None

    chunks = _split_entries(
        sp.entries,
        size=size,
        card_type=card_type,
        has_material=has_material,
        material_text=m_text,
        forced_split_strings=forced_split_strings,
    )

    # Enforce max_cards
    max_cards = card_config.max_cards if card_config else None
    if max_cards is not None and len(chunks) > max_cards:
        if max_cards == 1:
            print(f"  Skipping {sp.name} (exceeds max_cards=1)")
            return []
        overflow: list[Entry] = []
        for chunk in chunks[max_cards:]:
            overflow.extend(chunk)
        chunks = chunks[:max_cards]
        chunks[-1].extend(overflow)
        print(f"  Warning: {sp.name} capped at {max_cards} card(s)")

    named = _make_continuation_entries(chunks, sp.name)

    slots: list[CardSlot] = []
    for i, (escaped_name, chunk) in enumerate(named):
        slots.append(
            CardSlot(
                name=escaped_name,
                time=sp.display_time(),
                range=sp.display_range(),
                components=sp.components.display(),
                duration=sp.duration[0].display() if sp.duration else "Special",
                material=m_text if i == 0 else "",
                entries=chunk,
                footer=sp.school_display(),
                level=level_str,
                source=source_name,
                size=size,
                card_type=card_type,
                font_pt=font_pt,
                baselineskip_pt=baseline_pt,
            )
        )
    return slots


def _slots_for_feat(
    feat: Feat,
    size: CardSize,
    card_config: CardConfig | None = None,
) -> list[CardSlot]:
    """Convert a Feat model to one or more CardSlots, splitting on overflow."""
    source_name = SOURCE_NAMES.get(feat.source, feat.source)
    prereq = format_prerequisite(feat.prerequisite) if feat.prerequisite else ""
    ability = format_ability(feat.ability) if feat.ability else ""
    has_prereq = bool(prereq)
    has_ability = bool(ability)

    # Flatten feat entries (deeply nested) into TextEntry/ListEntry list
    flat_strs = flatten_feat_entries(feat.entries)
    entries: list[Entry] = [TextEntry(text=s) for s in flat_strs if s.strip()]

    n_paragraphs = sum(1 for e in entries if isinstance(e, TextEntry))
    n_list_items = sum(len(e.items) for e in entries if isinstance(e, ListEntry))

    if card_config and card_config.font_size is not None:
        font_pt = card_config.font_size
        baseline_pt = baselineskip_for(font_pt)
    else:
        font_pt, baseline_pt = pick_font_size(
            _entries_text(entries),
            size=size,
            card_type=CardType.FEAT,
            has_prereq=has_prereq,
            has_ability=has_ability,
            n_paragraphs=n_paragraphs,
            n_list_items=n_list_items,
        )

    forced_split_strings = card_config.split_after if card_config else None

    chunks = _split_entries(
        entries,
        size=size,
        card_type=CardType.FEAT,
        has_prereq=has_prereq,
        has_ability=has_ability,
        forced_split_strings=forced_split_strings,
    )

    max_cards = card_config.max_cards if card_config else None
    if max_cards is not None and len(chunks) > max_cards:
        if max_cards == 1:
            print(f"  Skipping {feat.name} (exceeds max_cards=1)")
            return []
        overflow: list[Entry] = []
        for chunk in chunks[max_cards:]:
            overflow.extend(chunk)
        chunks = chunks[:max_cards]
        chunks[-1].extend(overflow)
        print(f"  Warning: {feat.name} capped at {max_cards} card(s)")

    named = _make_continuation_entries(chunks, feat.name)

    slots: list[CardSlot] = []
    for escaped_name, chunk in named:
        slots.append(
            CardSlot(
                name=escaped_name,
                entries=chunk,
                footer=source_name,
                prerequisite=prereq,
                ability=ability,
                source=source_name,
                size=size,
                card_type=CardType.FEAT,
                font_pt=font_pt,
                baselineskip_pt=baseline_pt,
            )
        )
    return slots


def _slots_for_feature(
    feature: ClassFeature,
    size: CardSize,
    card_config: CardConfig | None = None,
) -> list[CardSlot]:
    """Convert a ClassFeature model to one or more CardSlots."""
    source_name = SOURCE_NAMES.get(feature.source, feature.source)
    subclass = f" ({feature.subclassName})" if feature.subclassName else ""
    class_line = f"{feature.className}{subclass} Level {feature.level}"

    flat_strs = flatten_feat_entries(feature.entries)
    entries: list[Entry] = [TextEntry(text=s) for s in flat_strs if s.strip()]

    n_paragraphs = sum(1 for e in entries if isinstance(e, TextEntry))
    n_list_items = sum(len(e.items) for e in entries if isinstance(e, ListEntry))

    if card_config and card_config.font_size is not None:
        font_pt = card_config.font_size
        baseline_pt = baselineskip_for(font_pt)
    else:
        font_pt, baseline_pt = pick_font_size(
            _entries_text(entries),
            size=size,
            card_type=CardType.FEATURE,
            n_paragraphs=n_paragraphs,
            n_list_items=n_list_items,
        )

    forced_split_strings = card_config.split_after if card_config else None

    chunks = _split_entries(
        entries,
        size=size,
        card_type=CardType.FEATURE,
        forced_split_strings=forced_split_strings,
    )

    max_cards = card_config.max_cards if card_config else None
    if max_cards is not None and len(chunks) > max_cards:
        if max_cards == 1:
            print(f"  Skipping {feature.name} (exceeds max_cards=1)")
            return []
        overflow: list[Entry] = []
        for chunk in chunks[max_cards:]:
            overflow.extend(chunk)
        chunks = chunks[:max_cards]
        chunks[-1].extend(overflow)
        print(f"  Warning: {feature.name} capped at {max_cards} card(s)")

    named = _make_continuation_entries(chunks, feature.name)

    slots: list[CardSlot] = []
    for escaped_name, chunk in named:
        slots.append(
            CardSlot(
                name=escaped_name,
                entries=chunk,
                footer=source_name,
                class_line=class_line,
                source=source_name,
                size=size,
                card_type=CardType.FEATURE,
                font_pt=font_pt,
                baselineskip_pt=baseline_pt,
            )
        )
    return slots


def _slots_for_racial_feature(
    feature: RacialFeature,
    size: CardSize,
    card_config: CardConfig | None = None,
) -> list[CardSlot]:
    """Convert a RacialFeature model to one or more CardSlots."""
    source_name = SOURCE_NAMES.get(feature.source, feature.source)
    race_line = feature.raceName if feature.raceName else ""

    flat_strs = flatten_feat_entries(feature.entries)
    entries: list[Entry] = [TextEntry(text=s) for s in flat_strs if s.strip()]

    n_paragraphs = sum(1 for e in entries if isinstance(e, TextEntry))
    n_list_items = sum(len(e.items) for e in entries if isinstance(e, ListEntry))

    if card_config and card_config.font_size is not None:
        font_pt = card_config.font_size
        baseline_pt = baselineskip_for(font_pt)
    else:
        font_pt, baseline_pt = pick_font_size(
            _entries_text(entries),
            size=size,
            card_type=CardType.RACIAL_FEATURE,
            n_paragraphs=n_paragraphs,
            n_list_items=n_list_items,
        )

    forced_split_strings = card_config.split_after if card_config else None

    chunks = _split_entries(
        entries,
        size=size,
        card_type=CardType.RACIAL_FEATURE,
        forced_split_strings=forced_split_strings,
    )

    max_cards = card_config.max_cards if card_config else None
    if max_cards is not None and len(chunks) > max_cards:
        if max_cards == 1:
            print(f"  Skipping {feature.name} (exceeds max_cards=1)")
            return []
        overflow: list[Entry] = []
        for chunk in chunks[max_cards:]:
            overflow.extend(chunk)
        chunks = chunks[:max_cards]
        chunks[-1].extend(overflow)
        print(f"  Warning: {feature.name} capped at {max_cards} card(s)")

    named = _make_continuation_entries(chunks, feature.name)

    slots: list[CardSlot] = []
    for escaped_name, chunk in named:
        slots.append(
            CardSlot(
                name=escaped_name,
                entries=chunk,
                footer=source_name,
                race_line=race_line,
                source=source_name,
                size=size,
                card_type=CardType.RACIAL_FEATURE,
                font_pt=font_pt,
                baselineskip_pt=baseline_pt,
            )
        )
    return slots


def generate_spells(
    data_dir: str | None = None,
    output_dir: str = "cards",
    size: CardSize = CardSize.MTG,
    source: str | None = None,
    spell_class: str | None = None,
    dry_run: bool = False,
    skip_overflow: bool = False,
    config: dict | None = None,
    cli_font_size: float | None = None,
) -> list[Spell]:
    """Load, filter, and render spells to a multi-page PDF."""
    raw_spells = load_spells(data_dir)
    filtered = filter_spells(raw_spells, source=source, spell_class=spell_class)

    if not filtered:
        print("No spells match the given filters.")
        return []

    filtered.sort(key=lambda s: (s.get("level", 0), s.get("name", "")))
    models: list[Spell] = [_spell_to_model(s) for s in filtered]

    def _card_type(sp: Spell) -> CardType:
        m = sp.components.m
        if isinstance(m, str) and m not in ("", "false"):
            return CardType.SPELL_WITH_MATERIAL
        return CardType.SPELL

    if skip_overflow and size == CardSize.MTG:
        kept: list[Spell] = []
        skipped: list[str] = []
        for m in models:
            ct = _card_type(m)
            has_mat = isinstance(m.components.m, str) and m.components.m not in (
                "",
                "false",
            )
            from .renderer.layout import entries_fit as _entries_fit

            text = _entries_text(m.entries)
            n_paragraphs = sum(1 for e in m.entries if isinstance(e, TextEntry))
            n_list_items = sum(
                len(e.items) for e in m.entries if isinstance(e, ListEntry)
            )
            if not _entries_fit(
                text,
                size=size,
                card_type=ct,
                has_material=has_mat,
                n_paragraphs=n_paragraphs,
                n_list_items=n_list_items,
            ):
                count = _entries_char_count(m.entries)
                skipped.append(f"  {m.name} ({count:.1f} eff chars)")
            else:
                kept.append(m)
        if skipped:
            print(f"Skipping {len(skipped)} spell(s) that exceed one card:")
            for s in skipped:
                print(s)
        models = kept

    stem = _output_stem(output_dir, source, spell_class, size)
    tex_path = stem + ".tex"
    pdf_path = stem + ".pdf"

    if dry_run:
        cp_page = _CARDS_PER_PAGE[size]
        total_pages = (len(models) + cp_page - 1) // cp_page
        print(f"Found {len(models)} spells → {total_pages} page(s)")
        print(f"  [dry run] would write {tex_path}")
        print(f"  [dry run] would compile {pdf_path}")
        return models

    os.makedirs(output_dir, exist_ok=True)

    all_slots: list[CardSlot] = []
    for m in models:
        cc = resolve_card_config(
            config or {}, "spells", m.source, m.name, cli_font_size
        )
        all_slots.extend(_slots_for_spell(m, size, card_config=cc))

    card_type = (
        CardType.SPELL_WITH_MATERIAL
        if any(s.card_type == CardType.SPELL_WITH_MATERIAL for s in all_slots)
        else CardType.SPELL
    )

    html = render_document(all_slots, size, card_type)
    write_pdf(html, pdf_path)
    total_pages = (len(all_slots) + _CARDS_PER_PAGE[size] - 1) // _CARDS_PER_PAGE[size]
    print(f"Found {len(models)} spells → {total_pages} page(s)")
    print(f"  ✓ {pdf_path}")

    return models


def generate_feats(
    data_dir: str | None = None,
    output_dir: str = "cards",
    size: CardSize = CardSize.MTG,
    source: str | None = None,
    dry_run: bool = False,
    config: dict | None = None,
    cli_font_size: float | None = None,
) -> list[Feat]:
    """Load, filter, and render feats to a multi-page PDF."""
    raw_feats = load_feats(data_dir)
    filtered = filter_feats(raw_feats, source=source)

    if not filtered:
        print("No feats match the given filters.")
        return []

    filtered.sort(key=lambda f: f.get("name", ""))
    models = [Feat(**f) for f in filtered]

    stem = _output_stem(output_dir, source, None, size, prefix="feats")
    tex_path = stem + ".tex"
    pdf_path = stem + ".pdf"

    if dry_run:
        cp_page = _CARDS_PER_PAGE[size]
        total_pages = (len(models) + cp_page - 1) // cp_page
        print(f"Found {len(models)} feats → {total_pages} page(s)")
        print(f"  [dry run] would write {tex_path}")
        print(f"  [dry run] would compile {pdf_path}")
        return models

    os.makedirs(output_dir, exist_ok=True)

    all_slots: list[CardSlot] = []
    for m in models:
        cc = resolve_card_config(config or {}, "feats", m.source, m.name, cli_font_size)
        all_slots.extend(_slots_for_feat(m, size, card_config=cc))

    html = render_document(all_slots, size, CardType.FEAT)
    write_pdf(html, pdf_path)
    total_pages = (len(all_slots) + _CARDS_PER_PAGE[size] - 1) // _CARDS_PER_PAGE[size]
    print(f"Found {len(models)} feats → {total_pages} page(s)")
    print(f"  ✓ {pdf_path}")

    return models


def generate_class_features(
    data_dir: str | None = None,
    output_dir: str = "cards",
    size: CardSize = CardSize.MTG,
    source: str | None = None,
    class_name: str | None = None,
    dry_run: bool = False,
    config: dict | None = None,
    cli_font_size: float | None = None,
) -> list[ClassFeature]:
    """Load, filter, and render class features to a multi-page PDF."""
    raw_features = load_class_features(data_dir)
    filtered = filter_class_features(raw_features, source=source, class_name=class_name)

    if not filtered:
        print("No class features match the given filters.")
        return []

    filtered.sort(
        key=lambda f: (f.get("_className", ""), f.get("level", 0), f.get("name", ""))
    )
    models = [ClassFeature(**f) for f in filtered]

    stem = _output_stem(output_dir, source, class_name, size, prefix="features")
    tex_path = stem + ".tex"
    pdf_path = stem + ".pdf"

    if dry_run:
        cp_page = _CARDS_PER_PAGE[size]
        total_pages = (len(models) + cp_page - 1) // cp_page
        print(f"Found {len(models)} class features → {total_pages} page(s)")
        print(f"  [dry run] would write {tex_path}")
        print(f"  [dry run] would compile {pdf_path}")
        return models

    os.makedirs(output_dir, exist_ok=True)

    all_slots: list[CardSlot] = []
    for m in models:
        cc = resolve_card_config(
            config or {}, "features", m.source, m.name, cli_font_size
        )
        all_slots.extend(_slots_for_feature(m, size, card_config=cc))

    html = render_document(all_slots, size, CardType.FEATURE)
    write_pdf(html, pdf_path)
    total_pages = (len(all_slots) + _CARDS_PER_PAGE[size] - 1) // _CARDS_PER_PAGE[size]
    print(f"Found {len(models)} class features → {total_pages} page(s)")
    print(f"  ✓ {pdf_path}")

    return models


def generate_racial_features(
    data_dir: str | None = None,
    output_dir: str = "cards",
    size: CardSize = CardSize.MTG,
    source: str | None = None,
    race_name: str | None = None,
    dry_run: bool = False,
    config: dict | None = None,
    cli_font_size: float | None = None,
) -> list[RacialFeature]:
    """Load, filter, and render racial features to a multi-page PDF."""
    raw_features = load_racial_features(data_dir)
    filtered = filter_racial_features(raw_features, source=source, race_name=race_name)

    if not filtered:
        print("No racial features match the given filters.")
        return []

    filtered.sort(key=lambda f: (f.get("raceName", ""), f.get("name", "")))
    models = [RacialFeature(**f) for f in filtered]

    stem = _output_stem(output_dir, source, race_name, size, prefix="racial_features")
    tex_path = stem + ".tex"
    pdf_path = stem + ".pdf"

    if dry_run:
        cp_page = _CARDS_PER_PAGE[size]
        total_pages = (len(models) + cp_page - 1) // cp_page
        print(f"Found {len(models)} racial features → {total_pages} page(s)")
        print(f"  [dry run] would write {tex_path}")
        print(f"  [dry run] would compile {pdf_path}")
        return models

    os.makedirs(output_dir, exist_ok=True)

    all_slots: list[CardSlot] = []
    for m in models:
        cc = resolve_card_config(
            config or {}, "racial_features", m.source, m.name, cli_font_size
        )
        all_slots.extend(_slots_for_racial_feature(m, size, card_config=cc))

    html = render_document(all_slots, size, CardType.RACIAL_FEATURE)
    write_pdf(html, pdf_path)
    total_pages = (len(all_slots) + _CARDS_PER_PAGE[size] - 1) // _CARDS_PER_PAGE[size]
    print(f"Found {len(models)} racial features → {total_pages} page(s)")
    print(f"  ✓ {pdf_path}")

    return models
