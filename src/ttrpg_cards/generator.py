"""Generate spell card LaTeX files from 5etools data."""

from __future__ import annotations

import re
from pathlib import Path

from .config import CardConfig, resolve_card_config
from .data_loader import (
    filter_class_features,
    filter_feats,
    filter_racial_features,
    filter_spells,
    load_class_features,
    load_feats,
    load_racial_features,
    load_spells,
)
from .feat_utils import (
    SOURCE_NAMES,
    flatten_feat_entries,
    format_ability,
    format_prerequisite,
)
from .models import (
    CardSize,
    CardSlot,
    CardType,
    ClassFeature,
    Components,
    Duration,
    Entry,
    Feat,
    ListEntry,
    RacialFeature,
    Range,
    ScalingLevelDice,
    Spell,
    TextEntry,
    TimeUnit,
)
from .renderer import render_document, write_pdf
from .renderer.layout import baselineskip_for, pick_font_size
from .text import strip_5etools_tags

# Cards per page for layout generation
_CARDS_PER_PAGE = {CardSize.MTG: 8, CardSize.THREE_BY_FIVE: 4}


def _compile_time_pattern() -> re.Pattern:  # type: ignore[type-arg]
    return re.compile(
        r"^(\d+)\s+(second|minute|hour|turn|rounds?|action|bonus action|reaction|special)$",
        re.IGNORECASE,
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


def _split_entries(
    entries: list[Entry],
    forced_split_strings: list[str] | None = None,
) -> list[list[Entry]]:
    """Split entries at user-configured split points only.

    No auto-splitting is performed.  If ``forced_split_strings`` is ``None``
    or an empty list, all entries are returned as a single group (one card).

    Parameters
    ----------
    forced_split_strings
        Substring matches against all entry text.  For a ``TextEntry`` the
        text is split at the substring position — everything up through the
        match goes on the current card, and the remainder starts the next
        card.  For a ``ListEntry`` the list is split at the item containing
        the match — items up through the match go on the current card, and
        the remaining items start the next card.  Entries are matched in the
        order given; each string is consumed by the first entry (from the
        start) that contains it.
    """
    if not forced_split_strings:
        return [entries]

    # Work on a copy so we can insert split-off text in place
    work: list[Entry] = list(entries)
    groups: list[list[Entry]] = []
    remaining = list(forced_split_strings)
    start = 0
    i = 0
    while i < len(work) and remaining:
        s = remaining[0]
        txt = _entry_text(work[i])
        if s not in txt:
            i += 1
            continue

        preceding = work[start:i]
        this = work[i]

        if isinstance(this, TextEntry):
            pos = txt.index(s) + len(s)
            if pos < len(this.text):
                # Split within the entry — text up to match closes the group
                before = this.text[:pos].rstrip()
                after = this.text[pos:].lstrip()
                chunk = list(preceding)
                if before:
                    chunk.append(TextEntry(text=before))
                groups.append(chunk)
                # The remainder stays in place as the start of the next group
                work[i] = TextEntry(text=after)
                start = i
            else:
                # Match at end of entry — boundary split (keep entry whole)
                groups.append([*preceding, this])
                start = i + 1
        else:
            # ListEntry — split within the list at the matching item
            _split_list_entry(work, i, s, preceding, groups)
            start = i
            remaining.pop(0)
            i += 1
            continue

        remaining.pop(0)
        i += 1

    if start < len(work):
        groups.append(work[start:])

    return groups


def _split_list_entry(
    work: list[Entry],
    idx: int,
    split_str: str,
    preceding: list[Entry],
    groups: list[list[Entry]],
) -> None:
    """Split a ListEntry at the item containing *split_str*.

    Items up through the match go into the current group.  The remainder
    (partial item text + any trailing items) replaces the entry at *idx*
    to start the next group.
    """
    entry = work[idx]
    if not isinstance(entry, ListEntry):
        groups.append([*preceding, entry])
        return

    # Find which item contains the split string
    for item_idx, item_text in enumerate(entry.items):
        if split_str in item_text:
            pos = item_text.index(split_str) + len(split_str)
            # Items before this one go on the current card
            before_items = entry.items[:item_idx]
            # Split this item
            before_text = item_text[:pos].rstrip()
            after_text = item_text[pos:].lstrip()
            # Build the first group's list entry
            first_list = before_items + ([before_text] if before_text else [])
            # Build the remainder list entry
            after_items = ([after_text] if after_text else []) + entry.items[item_idx + 1 :]

            chunk = list(preceding)
            if first_list:
                chunk.append(ListEntry(items=first_list))
            groups.append(chunk)

            if after_items:
                work[idx] = ListEntry(items=after_items)
            else:
                # No remainder — remove the entry entirely
                work.pop(idx)
            return

    # Fallback: split string not found in any single item (shouldn't happen
    # since _entry_text confirmed it's in the joined text).  Keep whole.
    groups.append([*preceding, entry])


def _would_split(
    entries: list[Entry],
    forced_split_strings: list[str] | None,
) -> bool:
    """Check if entries would be split into multiple cards."""
    chunks = _split_entries(entries, forced_split_strings=forced_split_strings)
    return len(chunks) > 1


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
    time_models = [
        TimeUnit(number=t.get("number", 1), unit=t.get("unit", "action"))
        for t in time_list
        if isinstance(t, dict)
    ]

    if not time_models:
        raw_time = raw.get("time_raw", "1 action")
        num, unit = _parse_time(raw_time)
        time_models.append(TimeUnit(number=num, unit=unit))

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
    duration_models: list[Duration] = []
    for d in duration_list:
        if isinstance(d, dict):
            dtype = d.get("type", "timed")
            dvalue = d.get("value")
            dunit = d.get("unit")
            if "duration" in d and isinstance(d["duration"], dict):
                nested = d["duration"]
                dtype = dtype or "timed"
                dvalue = dvalue if dvalue is not None else nested.get("amount")
                dunit = dunit if dunit is not None else nested.get("type")
            if "duration" in d and not isinstance(d["duration"], dict) and not dtype:
                dtype = "timed"
                dvalue = None
                dunit = str(d["duration"])
            try:
                dvalue_int = int(dvalue) if dvalue is not None else None  # type: ignore[arg-type]
            except (TypeError, ValueError):
                dvalue_int = None
            duration_models.append(
                Duration(
                    type=str(dtype) if dtype else "timed",
                    value=dvalue_int,
                    unit=str(dunit) if dunit else None,
                )
            )
        elif isinstance(d, str):
            duration_models.append(Duration(type="special", value=None, unit=None))

    if not duration_models:
        duration_models.append(Duration(type="instant", value=None, unit=None))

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
                _clean_entry_text(item) for item in entry.get("items", []) if isinstance(item, str)
            ]
            if items:
                entries.append(ListEntry(items=items))
        elif isinstance(entry, str):
            entries.append(TextEntry(text=_clean_entry_text(entry)))

    raw_entries_higher = raw.get("entriesHigherLevel", [])
    entries_higher: list[TextEntry | ListEntry] = []
    for entry in raw_entries_higher:
        if isinstance(entry, dict):
            inner_entries = entry.get("entries", [])
            entries_higher.extend(
                TextEntry(text=_clean_entry_text(inner))
                for inner in inner_entries
                if isinstance(inner, str)
            )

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
        time=list(time_models),
        range=range_obj,
        components=components_obj,
        duration=list(duration_models),
        entries=entries,
        entriesHigherLevel=entries_higher,
        scalingLevelDice=scaling_level_dice,
        damageInflict=raw.get("damageInflict"),
        savingThrow=raw.get("savingThrow"),
        miscTags=raw.get("miscTags"),
        areaTags=raw.get("areaTags"),
        meta=meta,
    )


def _output_stem(
    output_dir: str,
    source: str | None,
    spell_class: str | None,
    size: CardSize | None = None,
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
    return str(Path(output_dir) / name)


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

    entries_higher = sp.entriesHigherLevel or []
    n_paragraphs = sum(1 for e in sp.entries if isinstance(e, TextEntry)) + sum(
        1 for e in entries_higher if isinstance(e, TextEntry)
    )
    n_list_items = sum(len(e.items) for e in sp.entries if isinstance(e, ListEntry)) + sum(
        len(e.items) for e in entries_higher if isinstance(e, ListEntry)
    )

    all_entries_text = "  ".join(
        filter(None, [_entries_text(sp.entries), _entries_text(entries_higher)])
    )

    # Font size: override (CLI > per-card > defaults) or dynamic
    if card_config and card_config.font_size is not None:
        font_pt = card_config.font_size
        baseline_pt = baselineskip_for(font_pt)
    else:
        font_pt, baseline_pt = pick_font_size(
            all_entries_text,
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
        forced_split_strings=forced_split_strings,
    )

    named = _make_continuation_entries(chunks, sp.name)

    slots: list[CardSlot] = []
    for i, (escaped_name, chunk) in enumerate(named):
        is_last = i == len(named) - 1
        slots.append(
            CardSlot(
                name=escaped_name,
                time=sp.display_time(),
                range=sp.display_range(),
                components=sp.components.display(),
                duration=sp.duration[0].display() if sp.duration else "Special",
                material=m_text if i == 0 else "",
                entries=chunk,
                entries_higher_level=entries_higher if is_last else [],
                footer=f"{sp.school_display()} ({sp.source})",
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
        forced_split_strings=forced_split_strings,
    )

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
        forced_split_strings=forced_split_strings,
    )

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
    race_line = feature.raceName or ""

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
        forced_split_strings=forced_split_strings,
    )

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
    splits_only: bool = False,
    no_splits: bool = False,
    config: dict | None = None,
    cli_font_size: float | None = None,
) -> list[Spell]:
    """Load, filter, and render spells to a multi-page PDF."""
    raw_spells = load_spells(data_dir)
    filtered = filter_spells(raw_spells, source=source, spell_class=spell_class)

    if not filtered:
        return []

    filtered.sort(key=lambda s: (s.get("level", 0), s.get("name", "")))
    models: list[Spell] = [_spell_to_model(s) for s in filtered]

    if splits_only:
        kept_models: list[Spell] = []
        for m in models:
            cc = resolve_card_config(
                config or {}, "spells", CardSize.MTG.value, m.source, m.name, cli_font_size
            )
            forced_split_strings = cc.split_after
            if _would_split(m.entries, forced_split_strings):
                kept_models.append(m)
        models = kept_models

    if no_splits:
        kept_models = []
        for m in models:
            cc = resolve_card_config(
                config or {}, "spells", CardSize.MTG.value, m.source, m.name, cli_font_size
            )
            forced_split_strings = cc.split_after
            if not _would_split(m.entries, forced_split_strings):
                kept_models.append(m)
        models = kept_models

    stem = _output_stem(output_dir, source, spell_class, size, prefix="spells")
    pdf_path = stem + ".pdf"

    if dry_run:
        cp_page = _CARDS_PER_PAGE[size]
        (len(models) + cp_page - 1) // cp_page
        return models

    Path(output_dir).mkdir(parents=True, exist_ok=True)

    all_slots: list[CardSlot] = []
    for m in models:
        cc = resolve_card_config(
            config or {}, "spells", size.value, m.source, m.name, cli_font_size
        )
        all_slots.extend(_slots_for_spell(m, size, card_config=cc))

    card_type = (
        CardType.SPELL_WITH_MATERIAL
        if any(s.card_type == CardType.SPELL_WITH_MATERIAL for s in all_slots)
        else CardType.SPELL
    )

    html = render_document(all_slots, size, card_type)
    write_pdf(html, pdf_path)
    (len(all_slots) + _CARDS_PER_PAGE[size] - 1) // _CARDS_PER_PAGE[size]

    return models


def generate_feats(
    data_dir: str | None = None,
    output_dir: str = "cards",
    size: CardSize = CardSize.MTG,
    source: str | None = None,
    dry_run: bool = False,
    splits_only: bool = False,
    no_splits: bool = False,
    config: dict | None = None,
    cli_font_size: float | None = None,
) -> list[Feat]:
    """Load, filter, and render feats to a multi-page PDF."""
    raw_feats = load_feats(data_dir)
    filtered = filter_feats(raw_feats, source=source)

    if not filtered:
        return []

    filtered.sort(key=lambda f: f.get("name", ""))
    models = [Feat(**f) for f in filtered]

    if splits_only:
        kept_models: list[Feat] = []
        for m in models:
            cc = resolve_card_config(
                config or {}, "feats", CardSize.MTG.value, m.source, m.name, cli_font_size
            )
            flat_strs = flatten_feat_entries(m.entries)
            entries: list[Entry] = [TextEntry(text=s) for s in flat_strs if s.strip()]
            forced_split_strings = cc.split_after
            if _would_split(entries, forced_split_strings):
                kept_models.append(m)
        models = kept_models

    if no_splits:
        kept_models = []
        for m in models:
            cc = resolve_card_config(
                config or {}, "feats", CardSize.MTG.value, m.source, m.name, cli_font_size
            )
            flat_strs = flatten_feat_entries(m.entries)
            entries = [TextEntry(text=s) for s in flat_strs if s.strip()]
            forced_split_strings = cc.split_after
            if not _would_split(entries, forced_split_strings):
                kept_models.append(m)
        models = kept_models

    stem = _output_stem(output_dir, source, None, size, prefix="feats")
    pdf_path = stem + ".pdf"

    if dry_run:
        cp_page = _CARDS_PER_PAGE[size]
        (len(models) + cp_page - 1) // cp_page
        return models

    Path(output_dir).mkdir(parents=True, exist_ok=True)

    all_slots: list[CardSlot] = []
    for m in models:
        cc = resolve_card_config(config or {}, "feats", size.value, m.source, m.name, cli_font_size)
        all_slots.extend(_slots_for_feat(m, size, card_config=cc))

    html = render_document(all_slots, size, CardType.FEAT)
    write_pdf(html, pdf_path)
    (len(all_slots) + _CARDS_PER_PAGE[size] - 1) // _CARDS_PER_PAGE[size]

    return models


def generate_class_features(
    data_dir: str | None = None,
    output_dir: str = "cards",
    size: CardSize = CardSize.MTG,
    source: str | None = None,
    class_name: str | None = None,
    dry_run: bool = False,
    splits_only: bool = False,
    no_splits: bool = False,
    config: dict | None = None,
    cli_font_size: float | None = None,
) -> list[ClassFeature]:
    """Load, filter, and render class features to a multi-page PDF."""
    raw_features = load_class_features(data_dir)
    filtered = filter_class_features(raw_features, source=source, class_name=class_name)

    if not filtered:
        return []

    filtered.sort(key=lambda f: (f.get("_className", ""), f.get("level", 0), f.get("name", "")))
    models = [ClassFeature(**f) for f in filtered]

    if splits_only:
        kept_models: list[ClassFeature] = []
        for m in models:
            cc = resolve_card_config(
                config or {}, "features", CardSize.MTG.value, m.source, m.name, cli_font_size
            )
            flat_strs = flatten_feat_entries(m.entries)
            entries: list[Entry] = [TextEntry(text=s) for s in flat_strs if s.strip()]
            forced_split_strings = cc.split_after
            if _would_split(entries, forced_split_strings):
                kept_models.append(m)
        models = kept_models

    if no_splits:
        kept_models = []
        for m in models:
            cc = resolve_card_config(
                config or {}, "features", CardSize.MTG.value, m.source, m.name, cli_font_size
            )
            flat_strs = flatten_feat_entries(m.entries)
            entries = [TextEntry(text=s) for s in flat_strs if s.strip()]
            forced_split_strings = cc.split_after
            if not _would_split(entries, forced_split_strings):
                kept_models.append(m)
        models = kept_models

    stem = _output_stem(output_dir, source, class_name, size, prefix="class_features")
    pdf_path = stem + ".pdf"

    if dry_run:
        cp_page = _CARDS_PER_PAGE[size]
        (len(models) + cp_page - 1) // cp_page
        return models

    Path(output_dir).mkdir(parents=True, exist_ok=True)

    all_slots: list[CardSlot] = []
    for m in models:
        cc = resolve_card_config(
            config or {}, "features", size.value, m.source, m.name, cli_font_size
        )
        all_slots.extend(_slots_for_feature(m, size, card_config=cc))

    html = render_document(all_slots, size, CardType.FEATURE)
    write_pdf(html, pdf_path)
    (len(all_slots) + _CARDS_PER_PAGE[size] - 1) // _CARDS_PER_PAGE[size]

    return models


def generate_racial_features(
    data_dir: str | None = None,
    output_dir: str = "cards",
    size: CardSize = CardSize.MTG,
    source: str | None = None,
    race_name: str | None = None,
    dry_run: bool = False,
    splits_only: bool = False,
    no_splits: bool = False,
    config: dict | None = None,
    cli_font_size: float | None = None,
) -> list[RacialFeature]:
    """Load, filter, and render racial features to a multi-page PDF."""
    raw_features = load_racial_features(data_dir)
    filtered = filter_racial_features(raw_features, source=source, race_name=race_name)

    if not filtered:
        return []

    filtered.sort(key=lambda f: (f.get("raceName", ""), f.get("name", "")))
    models = [RacialFeature(**f) for f in filtered]

    if splits_only:
        kept_models: list[RacialFeature] = []
        for m in models:
            cc = resolve_card_config(
                config or {}, "racial_features", CardSize.MTG.value, m.source, m.name, cli_font_size
            )
            flat_strs = flatten_feat_entries(m.entries)
            entries: list[Entry] = [TextEntry(text=s) for s in flat_strs if s.strip()]
            forced_split_strings = cc.split_after
            if _would_split(entries, forced_split_strings):
                kept_models.append(m)
        models = kept_models

    if no_splits:
        kept_models = []
        for m in models:
            cc = resolve_card_config(
                config or {}, "racial_features", CardSize.MTG.value, m.source, m.name, cli_font_size
            )
            flat_strs = flatten_feat_entries(m.entries)
            entries = [TextEntry(text=s) for s in flat_strs if s.strip()]
            forced_split_strings = cc.split_after
            if not _would_split(entries, forced_split_strings):
                kept_models.append(m)
        models = kept_models

    stem = _output_stem(output_dir, source, race_name, size, prefix="racial_features")
    pdf_path = stem + ".pdf"

    if dry_run:
        cp_page = _CARDS_PER_PAGE[size]
        (len(models) + cp_page - 1) // cp_page
        return models

    Path(output_dir).mkdir(parents=True, exist_ok=True)

    all_slots: list[CardSlot] = []
    for m in models:
        cc = resolve_card_config(
            config or {}, "racial_features", size.value, m.source, m.name, cli_font_size
        )
        all_slots.extend(_slots_for_racial_feature(m, size, card_config=cc))

    html = render_document(all_slots, size, CardType.RACIAL_FEATURE)
    write_pdf(html, pdf_path)
    (len(all_slots) + _CARDS_PER_PAGE[size] - 1) // _CARDS_PER_PAGE[size]

    return models
