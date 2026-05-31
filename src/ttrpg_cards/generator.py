"""Generate card PDFs from 5etools data.

Pipeline: load → filter → model → CardSlot → HTML → PDF.
Four public entry points (generate_spells, generate_feats,
generate_class_features, generate_racial_features) share a
single generic orchestrator.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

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
from .renderer import render_document
from .renderer import write_pdf as _write_pdf
from .renderer.layout import baselineskip_for, pick_font_size
from .text import strip_5etools_tags

if TYPE_CHECKING:
    from collections.abc import Callable

# Cards per page for layout generation
_CARDS_PER_PAGE = {CardSize.MTG: 8, CardSize.THREE_BY_FIVE: 4}


# ── Time parsing ──────────────────────────────────────────────────────────────

_TIME_RE = re.compile(
    r"^(\d+)\s+(second|minute|hour|turn|rounds?|action|bonus action|reaction|special)$",
    re.IGNORECASE,
)


def _parse_time(time_str: str) -> tuple[int, str]:
    """Parse a casting time string like '1 action' or 'bonus action' into (number, unit)."""
    m = _TIME_RE.match(time_str.strip())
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


# ── Entry helpers ─────────────────────────────────────────────────────────────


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


# ── Entry splitting ───────────────────────────────────────────────────────────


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
                before = this.text[:pos].rstrip()
                after = this.text[pos:].lstrip()
                chunk = list(preceding)
                if before:
                    chunk.append(TextEntry(text=before))
                groups.append(chunk)
                work[i] = TextEntry(text=after)
                start = i
            else:
                groups.append([*preceding, this])
                start = i + 1
        else:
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
    """Split a ListEntry at the item containing *split_str*."""
    entry = work[idx]
    if not isinstance(entry, ListEntry):
        groups.append([*preceding, entry])
        return

    for item_idx, item_text in enumerate(entry.items):
        if split_str in item_text:
            pos = item_text.index(split_str) + len(split_str)
            before_items = entry.items[:item_idx]
            before_text = item_text[:pos].rstrip()
            after_text = item_text[pos:].lstrip()
            first_list = before_items + ([before_text] if before_text else [])
            after_items = ([after_text] if after_text else []) + entry.items[item_idx + 1 :]

            chunk = list(preceding)
            if first_list:
                chunk.append(ListEntry(items=first_list))
            groups.append(chunk)

            if after_items:
                work[idx] = ListEntry(items=after_items)
            else:
                work.pop(idx)
            return

    groups.append([*preceding, entry])


def _would_split(
    entries: list[Entry],
    forced_split_strings: list[str] | None,
) -> bool:
    """Check if entries would be split into multiple cards."""
    return len(_split_entries(entries, forced_split_strings=forced_split_strings)) > 1


def _make_continuation_entries(
    chunks: list[list[Entry]], name: str
) -> list[tuple[str, list[Entry]]]:
    """Tag each chunk with a [N/total] suffix on the name."""
    total = len(chunks)
    if total == 1:
        return [(name, chunks[0])]
    return [(f"{name} [{i}/{total}]", chunk) for i, chunk in enumerate(chunks, 1)]


# ── Spell model conversion ────────────────────────────────────────────────────


def _parse_time_field(raw: dict) -> list[TimeUnit]:  # type: ignore[type-arg]
    time_list = raw.get("time", [])
    models = [
        TimeUnit(number=t.get("number", 1), unit=t.get("unit", "action"))
        for t in time_list
        if isinstance(t, dict)
    ]
    if not models:
        raw_time = raw.get("time_raw", "1 action")
        num, unit = _parse_time(raw_time)
        models.append(TimeUnit(number=num, unit=unit))
    return models


def _parse_range_field(raw: dict) -> Range:
    range_data = raw.get("range", {})
    range_dict: dict[str, Any] = {"type": "point"}
    if isinstance(range_data, dict):
        range_dict["type"] = range_data.get("type", "point")
        dist = range_data.get("distance", {})
        if isinstance(dist, dict):
            range_dict["distance"] = {
                "type": dist.get("type", "feet"),
                "amount": dist.get("amount", None),
            }
        elif isinstance(dist, (int, float)):
            range_dict["distance"] = {"type": "feet", "amount": dist}
        elif isinstance(dist, str):
            range_dict["distance"] = {"type": "self", "amount": dist}
    return Range(**range_dict)


def _parse_duration_field(raw: dict) -> list[Duration]:
    duration_list = raw.get("duration", [])
    models: list[Duration] = []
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
            models.append(
                Duration(
                    type=str(dtype) if dtype else "timed",
                    value=dvalue_int,
                    unit=str(dunit) if dunit else None,
                )
            )
        elif isinstance(d, str):
            models.append(Duration(type="special", value=None, unit=None))
    if not models:
        models.append(Duration(type="instant", value=None, unit=None))
    return models


def _parse_components_field(raw: dict) -> Components:
    comp_data = raw.get("components", {})
    comp_dict: dict[str, Any] = {"v": False, "s": False, "m": False}
    if isinstance(comp_data, dict):
        comp_dict["v"] = bool(comp_data.get("v"))
        comp_dict["s"] = bool(comp_data.get("s"))
        m_val = comp_data.get("m")
        if isinstance(m_val, dict):
            comp_dict["m"] = m_val.get("text", "material")
        elif isinstance(m_val, str):
            comp_dict["m"] = m_val if m_val != "false" else False
        else:
            comp_dict["m"] = bool(m_val)
    return Components(**comp_dict)


def _parse_spell_entries(raw: dict) -> tuple[list[Entry], list[Entry]]:
    entries: list[Entry] = []
    for entry in raw.get("entries", []):
        if isinstance(entry, dict) and entry.get("type") == "list":
            items = [
                _clean_entry_text(item) for item in entry.get("items", []) if isinstance(item, str)
            ]
            if items:
                entries.append(ListEntry(items=items))
        elif isinstance(entry, str):
            entries.append(TextEntry(text=_clean_entry_text(entry)))

    entries_higher: list[Entry] = []
    for entry in raw.get("entriesHigherLevel", []):
        if isinstance(entry, dict):
            inner_entries = entry.get("entries", [])
            entries_higher.extend(
                TextEntry(text=_clean_entry_text(inner))
                for inner in inner_entries
                if isinstance(inner, str)
            )

    return entries, entries_higher


def _spell_to_model(raw: dict) -> Spell:  # type: ignore[type-arg]
    """Convert a raw 5etools spell dict to a Spell model."""
    sd = raw.get("scalingLevelDice")
    if isinstance(sd, dict):
        sd = [sd]
    elif not isinstance(sd, list):
        sd = None
    scaling_level_dice = [ScalingLevelDice(**s) for s in sd] if sd else None

    entries, entries_higher = _parse_spell_entries(raw)

    return Spell(
        name=raw.get("name", "Unknown Spell"),
        source=raw.get("source", ""),
        page=raw.get("page", 0),
        srd=bool(raw.get("srd")),
        basicRules=bool(raw.get("basicRules")),
        level=raw.get("level", 0),
        school=raw.get("school", "?"),
        time=_parse_time_field(raw),
        range=_parse_range_field(raw),
        components=_parse_components_field(raw),
        duration=_parse_duration_field(raw),
        entries=entries,
        entriesHigherLevel=entries_higher,
        scalingLevelDice=scaling_level_dice,
        damageInflict=raw.get("damageInflict"),
        savingThrow=raw.get("savingThrow"),
        miscTags=raw.get("miscTags"),
        areaTags=raw.get("areaTags"),
        meta=raw.get("meta", {}),
    )


# ── Output stem ───────────────────────────────────────────────────────────────


def _output_stem(
    output_dir: str,
    source: str | None,
    classifier: str | None,
    size: CardSize | None = None,
    prefix: str = "",
) -> str:
    """Derive output file stem (no extension) from filters."""
    parts = []
    if prefix:
        parts.append(prefix)
    if source:
        parts.append(source.lower())
    if classifier:
        parts.append(classifier.lower().replace(" ", "_"))
    if size is not None:
        parts.append(size.value)
    name = "_".join(parts) if parts else "spells"
    return str(Path(output_dir) / name)


# ── Generic slot building ────────────────────────────────────────────────────


def _build_slots_generic(
    entries: list[Entry],
    name: str,
    size: CardSize,
    card_type: CardType,
    card_config: CardConfig | None,
    font_kwargs: dict[str, Any],
    build_slot: Callable[[int, bool, str, list[Entry], float, float], CardSlot],
) -> list[CardSlot]:
    """Generic slot-building pipeline.

    Parameters
    ----------
    entries
        The entry list to split.
    name
        Card name used for continuation tags (e.g. "Fireball").
    size, card_type, card_config
        Layout parameters.
    font_kwargs
        Extra kwargs forwarded to pick_font_size (e.g. has_material).
    build_slot
        Callback called once per chunk:
        (chunk_index, is_last, card_name, chunk_entries, font_pt, baseline_pt) → CardSlot
    """
    n_paragraphs = sum(1 for e in entries if isinstance(e, TextEntry))
    n_list_items = sum(len(e.items) for e in entries if isinstance(e, ListEntry))

    if card_config and card_config.font_size is not None:
        font_pt = card_config.font_size
        baseline_pt = baselineskip_for(font_pt)
    else:
        font_pt, baseline_pt = pick_font_size(
            _entries_text(entries),
            size=size,
            card_type=card_type,
            n_paragraphs=n_paragraphs,
            n_list_items=n_list_items,
            **font_kwargs,
        )

    forced_split_strings = card_config.split_after if card_config else None
    chunks = _split_entries(entries, forced_split_strings=forced_split_strings)
    named = _make_continuation_entries(chunks, name)

    return [
        build_slot(i, i == len(named) - 1, n, chunk, font_pt, baseline_pt)
        for i, (n, chunk) in enumerate(named)
    ]


def _slots_for_spell(
    sp: Spell,
    size: CardSize,
    card_config: CardConfig | None = None,
) -> list[CardSlot]:
    m_val = sp.components.m
    m_text = m_val if isinstance(m_val, str) and m_val not in ("", "false") else ""
    has_material = bool(m_text)
    card_type = CardType.SPELL_WITH_MATERIAL if has_material else CardType.SPELL
    source_name = SOURCE_NAMES.get(sp.source, sp.source)
    level_str = "Cantrip" if sp.level == 0 else f"Level {sp.level}"
    entries_higher = sp.entriesHigherLevel or []

    def _make(i: int, is_last: bool, n: str, chunk: list[Entry], fp: float, bp: float) -> CardSlot:
        return CardSlot(
            name=n,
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
            font_pt=fp,
            baselineskip_pt=bp,
        )

    return _build_slots_generic(
        entries=sp.entries,
        name=sp.name,
        size=size,
        card_type=card_type,
        card_config=card_config,
        font_kwargs={"has_material": has_material, "material_text": m_text},
        build_slot=_make,
    )


def _slots_for_feat(
    feat: Feat,
    size: CardSize,
    card_config: CardConfig | None = None,
) -> list[CardSlot]:
    source_name = SOURCE_NAMES.get(feat.source, feat.source)
    prereq = format_prerequisite(feat.prerequisite) if feat.prerequisite else ""
    ability = format_ability(feat.ability) if feat.ability else ""
    has_prereq = bool(prereq)
    has_ability = bool(ability)

    flat_strs = flatten_feat_entries(feat.entries)
    entries: list[Entry] = [TextEntry(text=s) for s in flat_strs if s.strip()]

    def _make(
        _i: int, _is_last: bool, n: str, chunk: list[Entry], fp: float, bp: float
    ) -> CardSlot:
        return CardSlot(
            name=n,
            entries=chunk,
            footer=source_name,
            prerequisite=prereq,
            ability=ability,
            source=source_name,
            size=size,
            card_type=CardType.FEAT,
            font_pt=fp,
            baselineskip_pt=bp,
        )

    return _build_slots_generic(
        entries=entries,
        name=feat.name,
        size=size,
        card_type=CardType.FEAT,
        card_config=card_config,
        font_kwargs={"has_prereq": has_prereq, "has_ability": has_ability},
        build_slot=_make,
    )


def _slots_for_feature(
    feature: ClassFeature,
    size: CardSize,
    card_config: CardConfig | None = None,
) -> list[CardSlot]:
    source_name = SOURCE_NAMES.get(feature.source, feature.source)
    subclass = f" ({feature.subclassName})" if feature.subclassName else ""
    class_line = f"{feature.className}{subclass} Level {feature.level}"

    flat_strs = flatten_feat_entries(feature.entries)
    entries: list[Entry] = [TextEntry(text=s) for s in flat_strs if s.strip()]

    def _make(
        _i: int, _is_last: bool, n: str, chunk: list[Entry], fp: float, bp: float
    ) -> CardSlot:
        return CardSlot(
            name=n,
            entries=chunk,
            footer=source_name,
            class_line=class_line,
            source=source_name,
            size=size,
            card_type=CardType.FEATURE,
            font_pt=fp,
            baselineskip_pt=bp,
        )

    return _build_slots_generic(
        entries=entries,
        name=feature.name,
        size=size,
        card_type=CardType.FEATURE,
        card_config=card_config,
        font_kwargs={},
        build_slot=_make,
    )


def _slots_for_racial_feature(
    feature: RacialFeature,
    size: CardSize,
    card_config: CardConfig | None = None,
) -> list[CardSlot]:
    source_name = SOURCE_NAMES.get(feature.source, feature.source)
    race_line = feature.raceName or ""

    flat_strs = flatten_feat_entries(feature.entries)
    entries: list[Entry] = [TextEntry(text=s) for s in flat_strs if s.strip()]

    def _make(
        _i: int, _is_last: bool, n: str, chunk: list[Entry], fp: float, bp: float
    ) -> CardSlot:
        return CardSlot(
            name=n,
            entries=chunk,
            footer=source_name,
            race_line=race_line,
            source=source_name,
            size=size,
            card_type=CardType.RACIAL_FEATURE,
            font_pt=fp,
            baselineskip_pt=bp,
        )

    return _build_slots_generic(
        entries=entries,
        name=feature.name,
        size=size,
        card_type=CardType.RACIAL_FEATURE,
        card_config=card_config,
        font_kwargs={},
        build_slot=_make,
    )


# ── Generic generator orchestrator ────────────────────────────────────────────


@dataclass
class _GenConfig[T]:
    """Per-type configuration for the generic generator."""

    loader: Callable[[str | None], list[dict]]
    filter_fn: Callable[[list[dict], str | None, str | None], list[dict]]
    sort_key: Callable[[dict], Any]
    model_converter: Callable[[dict], T]
    slots_builder: Callable[[T, CardSize, CardConfig | None], list[CardSlot]]
    entries_fn: Callable[[T], list[Entry]]
    name_source_fn: Callable[[T], tuple[str, str]]
    card_type: CardType
    prefix: str
    config_section: str


def _filter_splits[T](
    models: list[T],
    entries_fn: Callable[[T], list[Entry]],
    name_source_fn: Callable[[T], tuple[str, str]],
    config: dict | None,
    section: str,
    cli_font_size: float | None,
    keep_if_splits: bool,
) -> list[T]:
    """Filter models by whether they would split into multiple cards."""
    kept: list[T] = []
    for m in models:
        source, name = name_source_fn(m)
        cc = resolve_card_config(
            config or {},
            section,
            CardSize.MTG.value,
            source,
            name,
            cli_font_size,
        )
        would = _would_split(entries_fn(m), cc.split_after)
        if would == keep_if_splits:
            kept.append(m)
    return kept


def _generate[T](
    cfg: _GenConfig[T],
    data_dir: str | None,
    output_dir: str,
    size: CardSize,
    source: str | None,
    classifier: str | None,
    dry_run: bool,
    splits_only: bool,
    no_splits: bool,
    config: dict | None,
    cli_font_size: float | None,
    write_pdf: bool = True,
) -> list[T]:
    """Generic generator orchestrator shared by all four card types."""
    raw = cfg.loader(data_dir)
    filtered = cfg.filter_fn(raw, source, classifier)

    if not filtered:
        return []

    filtered.sort(key=cfg.sort_key)
    models = [cfg.model_converter(f) for f in filtered]

    if splits_only:
        models = _filter_splits(
            models,
            cfg.entries_fn,
            cfg.name_source_fn,
            config,
            cfg.config_section,
            cli_font_size,
            keep_if_splits=True,
        )

    if no_splits:
        models = _filter_splits(
            models,
            cfg.entries_fn,
            cfg.name_source_fn,
            config,
            cfg.config_section,
            cli_font_size,
            keep_if_splits=False,
        )

    stem = _output_stem(output_dir, source, classifier, size, prefix=cfg.prefix)
    pdf_path = stem + ".pdf"

    if dry_run:
        return models

    Path(output_dir).mkdir(parents=True, exist_ok=True)

    all_slots: list[CardSlot] = []
    for m in models:
        source_val, name_val = cfg.name_source_fn(m)
        cc = resolve_card_config(
            config or {},
            cfg.config_section,
            size.value,
            source_val,
            name_val,
            cli_font_size,
        )
        all_slots.extend(cfg.slots_builder(m, size, cc))

    html = render_document(all_slots, size, cfg.card_type)
    if write_pdf:
        _write_pdf(html, pdf_path)
    else:
        html_path = Path(pdf_path).with_suffix(".html")
        html_path.write_text(html, encoding="utf-8")

    return models


# ── Public entry points ──────────────────────────────────────────────────────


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
    write_pdf: bool = True,
) -> list[Spell]:
    """Load, filter, and render spells to a multi-page PDF."""
    return _generate(
        cfg=_GenConfig(
            loader=load_spells,
            filter_fn=lambda raw, source, classifier: filter_spells(
                raw, source=source, spell_class=classifier
            ),
            sort_key=lambda s: (s.get("level", 0), s.get("name", "")),
            model_converter=_spell_to_model,
            slots_builder=_slots_for_spell,
            card_type=CardType.SPELL,
            prefix="spells",
            config_section="spells",
            entries_fn=lambda m: m.entries,
            name_source_fn=lambda m: (m.source, m.name),
        ),
        data_dir=data_dir,
        output_dir=output_dir,
        size=size,
        source=source,
        classifier=spell_class,
        dry_run=dry_run,
        splits_only=splits_only,
        no_splits=no_splits,
        config=config,
        cli_font_size=cli_font_size,
        write_pdf=write_pdf,
    )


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
    write_pdf: bool = True,
) -> list[Feat]:
    """Load, filter, and render feats to a multi-page PDF."""
    return _generate(
        cfg=_GenConfig(
            loader=load_feats,
            filter_fn=lambda raw, source, _classifier: filter_feats(raw, source=source),
            sort_key=lambda f: f.get("name", ""),
            model_converter=lambda f: Feat(**f),
            slots_builder=_slots_for_feat,
            card_type=CardType.FEAT,
            prefix="feats",
            config_section="feats",
            entries_fn=lambda m: [
                TextEntry(text=s) for s in flatten_feat_entries(m.entries) if s.strip()
            ],
            name_source_fn=lambda m: (m.source, m.name),
        ),
        data_dir=data_dir,
        output_dir=output_dir,
        size=size,
        source=source,
        classifier=None,
        dry_run=dry_run,
        splits_only=splits_only,
        no_splits=no_splits,
        config=config,
        cli_font_size=cli_font_size,
        write_pdf=write_pdf,
    )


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
    write_pdf: bool = True,
) -> list[ClassFeature]:
    """Load, filter, and render class features to a multi-page PDF."""
    return _generate(
        cfg=_GenConfig(
            loader=load_class_features,
            filter_fn=lambda raw, source, classifier: filter_class_features(
                raw, source=source, class_name=classifier
            ),
            sort_key=lambda f: (f.get("_className", ""), f.get("level", 0), f.get("name", "")),
            model_converter=lambda f: ClassFeature(**f),
            slots_builder=_slots_for_feature,
            card_type=CardType.FEATURE,
            prefix="class_features",
            config_section="features",
            entries_fn=lambda m: [
                TextEntry(text=s) for s in flatten_feat_entries(m.entries) if s.strip()
            ],
            name_source_fn=lambda m: (m.source, m.name),
        ),
        data_dir=data_dir,
        output_dir=output_dir,
        size=size,
        source=source,
        classifier=class_name,
        dry_run=dry_run,
        splits_only=splits_only,
        no_splits=no_splits,
        config=config,
        cli_font_size=cli_font_size,
        write_pdf=write_pdf,
    )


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
    write_pdf: bool = True,
) -> list[RacialFeature]:
    """Load, filter, and render racial features to a multi-page PDF."""
    return _generate(
        cfg=_GenConfig(
            loader=load_racial_features,
            filter_fn=lambda raw, source, classifier: filter_racial_features(
                raw, source=source, race_name=classifier
            ),
            sort_key=lambda f: (f.get("raceName", ""), f.get("name", "")),
            model_converter=lambda f: RacialFeature(**f),
            slots_builder=_slots_for_racial_feature,
            card_type=CardType.RACIAL_FEATURE,
            prefix="racial_features",
            config_section="racial_features",
            entries_fn=lambda m: [
                TextEntry(text=s) for s in flatten_feat_entries(m.entries) if s.strip()
            ],
            name_source_fn=lambda m: (m.source, m.name),
        ),
        data_dir=data_dir,
        output_dir=output_dir,
        size=size,
        source=source,
        classifier=race_name,
        dry_run=dry_run,
        splits_only=splits_only,
        no_splits=no_splits,
        config=config,
        cli_font_size=cli_font_size,
        write_pdf=write_pdf,
    )
