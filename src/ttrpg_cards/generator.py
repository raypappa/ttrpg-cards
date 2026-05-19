"""Generate spell card LaTeX files from 5etools data."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from typing import List, Optional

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
    Components,
    Range,
    ScalingLevelDice,
    Spell,
    Feat,
    ClassFeature,
    RacialFeature,
)
from .templates import (
    render_document,
    _clean_entries,
    _effective_char_count,
    _slots_for_spell,
    _slots_for_feat,
    _slots_for_feature,
    _slots_for_racial_feature,
)


# Cards per page for layout generation
_CARDS_PER_PAGE = {CardSize.MTG: 8, CardSize.THREE_BY_FIVE: 4}

# Overflow thresholds keyed by (CardSize, has_material_component)
# With-material entries consume vertical space for italic text + rule, so threshold is lower.
_MAX_ENTRIES_CHARS: dict[tuple[CardSize, CardType], int] = {
    (CardSize.MTG, CardType.SPELL): 700,
    (CardSize.MTG, CardType.SPELL_WITH_MATERIAL): 650,
    (CardSize.THREE_BY_FIVE, CardType.SPELL): 1600,
    (CardSize.THREE_BY_FIVE, CardType.SPELL_WITH_MATERIAL): 1400,
    (CardSize.MTG, CardType.FEAT): 800,
    (CardSize.THREE_BY_FIVE, CardType.FEAT): 1600,
    (CardSize.MTG, CardType.FEATURE): 800,
    (CardSize.THREE_BY_FIVE, CardType.FEATURE): 1600,
    (CardSize.MTG, CardType.RACIAL_FEATURE): 800,
    (CardSize.THREE_BY_FIVE, CardType.RACIAL_FEATURE): 1600,
}


def _chunk(lst: list, size: int) -> list[list]:
    """Split a list into chunks of the given size."""
    return [lst[i : i + size] for i in range(0, len(lst), size)]


def render_pdf(
    tex_path: str,
    output_dir: str = "cards",
) -> Optional[str]:
    """Render a single .tex file to PDF via xelatex.

    Args:
        tex_path: Path to the .tex file.
        output_dir: Output directory for PDF files.

    Returns:
        Path to the generated PDF, or None if rendering failed.
    """
    pdf_output = tex_path.replace(".tex", ".pdf")

    pdf_dir = os.path.dirname(pdf_output)
    if pdf_dir:
        os.makedirs(pdf_dir, exist_ok=True)

    tex_dir = os.path.dirname(tex_path) or "."
    base_name = os.path.basename(tex_path).replace(".tex", "")

    _xelatex_cmd = [
        "xelatex",
        "-interaction=nonstopmode",
        "-output-directory",
        tex_dir,
        tex_path,
    ]
    subprocess.run(
        _xelatex_cmd,
        capture_output=True,
        text=True,
        timeout=60,
    )
    # Two passes required for tikz remember picture positioning
    subprocess.run(
        _xelatex_cmd,
        capture_output=True,
        text=True,
        timeout=60,
    )
    pdf_file = os.path.join(tex_dir, base_name + ".pdf")
    if os.path.exists(pdf_file):
        if os.path.abspath(pdf_file) != os.path.abspath(pdf_output):
            shutil.copy2(pdf_file, pdf_output)
        return pdf_file
    return None


def _compile_time_pattern() -> re.Pattern:
    return re.compile(
        r"^(\d+)\s+(second|minute|hour|turn|rounds?|action|bonus action|reaction|special)$",
        re.I,
    )


def _parse_time(time_str: str) -> tuple[int, str]:
    """Parse a casting time string like '1 action' or 'bonus action' into (number, unit)."""
    m = _compile_time_pattern().match(time_str.strip())
    if m:
        return int(m.group(1)), m.group(2).lower()
    # Handle special cases
    lower = time_str.strip().lower()
    if "bonus" in lower:
        return 1, "bonus action"
    if "reaction" in lower:
        return 1, "reaction"
    if "special" in lower:
        return 1, "special"
    if "minute" in lower:
        return 1, "minute"
    return 1, "action"  # default


def _parse_duration(duration_str: str) -> str:
    """Parse duration string like '1 min', 'concentration, up to 10 min'."""
    return duration_str.strip()


def _parse_range(range_str: str) -> str:
    """Parse range string like '60 ft.' or 'Self (10-foot radius)'."""
    return range_str.strip()


def _parse_components(components_str: str) -> str:
    """Parse components string like 'V, S, M (a tiny bell)'."""
    return components_str.strip()


def _get_casting_time_key(spell: dict) -> str:
    """Determine which casting time template key matches this spell."""
    raw_time = spell.get("time_raw", "")
    _, unit = _parse_time(raw_time)
    unit = unit.lower().strip()
    # Normalize
    if unit == "bonus action":
        return "bonus"
    if unit == "action":
        return "action"
    if unit == "reaction":
        return "reaction"
    if unit == "minute":
        return "minute"
    return "action"  # default


def _spell_to_model(raw: dict) -> Spell:
    """Convert a raw 5etools spell dict to a Spell model."""
    # Time parsing
    time_list = raw.get("time", [])
    time_models = []
    for t in time_list:
        if isinstance(t, dict):
            time_models.append(
                {
                    "number": t.get("number", 1),
                    "unit": t.get("unit", "action"),
                }
            )

    if not time_models:
        # Fallback: parse from time_raw
        raw_time = raw.get("time_raw", "1 action")
        num, unit = _parse_time(raw_time)
        time_models.append({"number": num, "unit": unit})

    # Range parsing
    range_data = raw.get("range", {})
    range_model: dict = {"type": "point"}
    if isinstance(range_data, dict):
        range_model["type"] = range_data.get("type", "point")
        dist = range_data.get("distance", {})
        if isinstance(dist, dict):
            dist_amount = dist.get("amount", None)
            range_model["distance"] = {
                "type": dist.get("type", "feet"),
                "amount": dist_amount,
            }
        elif isinstance(dist, (int, float)):
            range_model["distance"] = {"type": "feet", "amount": dist}
        elif isinstance(dist, str):
            range_model["distance"] = {"type": "self", "amount": dist}

    # Duration parsing
    duration_list = raw.get("duration", [])
    duration_models = []
    for d in duration_list:
        if isinstance(d, dict):
            inner = {}
            if "type" in d:
                inner["type"] = d["type"]
            if "value" in d:
                inner["value"] = d["value"]
            if "unit" in d:
                inner["unit"] = d["unit"]
            # Handle nested duration format: {"duration": {"type": "minute", "amount": 1}}
            if "duration" in d and isinstance(d["duration"], dict):
                nested = d["duration"]
                if "type" not in inner:
                    inner["type"] = "timed"
                if "value" not in inner:
                    inner["value"] = nested.get("amount")
                if "unit" not in inner:
                    inner["unit"] = nested.get("type")
            # Handle "duration" key as unit with implicit value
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

    # Components
    comp_data = raw.get("components", {})
    components_model = {
        "v": False,
        "s": False,
        "m": False,
    }
    if isinstance(comp_data, dict):
        components_model["v"] = bool(comp_data.get("v"))
        components_model["s"] = bool(comp_data.get("s"))
        m_val = comp_data.get("m")
        if isinstance(m_val, dict):
            # {"text": "a diamond worth...", "cost": 5000}
            components_model["m"] = m_val.get("text", "material")
        elif isinstance(m_val, str):
            components_model["m"] = m_val if m_val != "false" else False
        else:
            components_model["m"] = bool(m_val)

    # Meta
    meta = raw.get("meta", {})

    # Entries flattening: handle {'type': 'list', 'items': [...]} structures
    raw_entries = raw.get("entries", [])
    entries: list[str] = []
    for entry in raw_entries:
        if isinstance(entry, dict) and entry.get("type") == "list":
            for item in entry.get("items", []):
                if isinstance(item, str):
                    entries.append(item)
        elif isinstance(entry, str):
            entries.append(entry)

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


def generate_spells(
    data_dir: str | None = None,
    output_dir: str = "cards",
    size: CardSize = CardSize.MTG,
    source: str | None = None,
    spell_class: str | None = None,
    dry_run: bool = False,
    skip_overflow: bool = False,
) -> List[Spell]:
    """Load, filter, and render spells to a multi-page PDF.

    Args:
        data_dir: Path to 5etools spell data directory.
        output_dir: Directory to write the output files.
        size: Card size (MTG or 3×5).
        source: Filter by source abbreviation (e.g. "PHB").
        spell_class: Filter by class name (e.g. "Wizard", "Paladin").
        dry_run: If True, print what would be done without writing files.
        skip_overflow: If True, drop spells whose entries exceed one card.

    Returns:
        List of Spell models that would be (or were) included.
    """
    raw_spells = load_spells(data_dir)
    filtered = filter_spells(raw_spells, source=source, spell_class=spell_class)

    if not filtered:
        print("No spells match the given filters.")
        return []

    # Sort by level, then name
    filtered.sort(key=lambda s: (s.get("level", 0), s.get("name", "")))
    models: List[Spell] = [_spell_to_model(s) for s in filtered]

    def _card_type(sp: Spell) -> CardType:
        m = sp.components.m
        if isinstance(m, str) and m not in ("", "false"):
            return CardType.SPELL_WITH_MATERIAL
        return CardType.SPELL

    # Skip spells that would overflow when skip_overflow is set
    if skip_overflow and size == CardSize.MTG:
        kept: list[Spell] = []
        skipped: list[str] = []
        for m in models:
            ct = _card_type(m)
            max_chars = _MAX_ENTRIES_CHARS[(size, ct)]
            entries_len = _effective_char_count(_clean_entries(m.entries))
            if entries_len > max_chars:
                skipped.append(f"  {m.name} ({entries_len:.1f} eff chars)")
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

    # Build card slots from spell models (handles overflow splitting)
    all_slots: list = []
    for m in models:
        ct = _card_type(m)
        max_chars = _MAX_ENTRIES_CHARS[(size, ct)]
        all_slots.extend(_slots_for_spell(m, max_chars, size))

    latex = render_document(all_slots, size)
    total_pages = latex.count("\\clearpage") + 1
    print(f"Found {len(models)} spells → {total_pages} page(s)")
    with open(tex_path, "w", encoding="utf-8") as fh:
        fh.write(latex)
    print(f"  ✓ {tex_path}")

    result = render_pdf(tex_path, output_dir=output_dir)
    if result:
        print(f"  ✓ {result}")
    else:
        print(f"  ✗ PDF compilation failed — check {tex_path}")

    return models


def generate_feats(
    data_dir: str | None = None,
    output_dir: str = "cards",
    size: CardSize = CardSize.MTG,
    source: str | None = None,
    dry_run: bool = False,
) -> list[Feat]:
    """Load, filter, and render feats to a multi-page PDF.

    Args:
        data_dir: Path to 5etools data directory.
        output_dir: Directory to write the output files.
        size: Card size (MTG or 3×5).
        source: Filter by source abbreviation (e.g. "PHB").
        dry_run: If True, print what would be done without writing files.

    Returns:
        List of Feat models that would be (or were) included.
    """
    raw_feats = load_feats(data_dir)
    filtered = filter_feats(raw_feats, source=source)

    if not filtered:
        print("No feats match the given filters.")
        return []

    # Sort by name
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

    # Build card slots from feat models (handles overflow splitting)
    max_chars = _MAX_ENTRIES_CHARS[(size, CardType.FEAT)]
    all_slots: list = []
    for m in models:
        all_slots.extend(_slots_for_feat(m, max_chars, size))

    latex = render_document(all_slots, size, card_type=CardType.FEAT)
    total_pages = latex.count("\\clearpage") + 1
    print(f"Found {len(models)} feats → {total_pages} page(s)")
    with open(tex_path, "w", encoding="utf-8") as fh:
        fh.write(latex)
    print(f"  ✓ {tex_path}")

    result = render_pdf(tex_path, output_dir=output_dir)
    if result:
        print(f"  ✓ {result}")
    else:
        print(f"  ✗ PDF compilation failed — check {tex_path}")

    return models


def generate_class_features(
    data_dir: str | None = None,
    output_dir: str = "cards",
    size: CardSize = CardSize.MTG,
    source: str | None = None,
    class_name: str | None = None,
    dry_run: bool = False,
) -> list[ClassFeature]:
    """Load, filter, and render class features to a multi-page PDF.

    Args:
        data_dir: Path to 5etools data directory.
        output_dir: Directory to write the output files.
        size: Card size (MTG or 3x5).
        source: Filter by source abbreviation (e.g. "PHB").
        class_name: Filter by class name (e.g. "Wizard", "Paladin").
        dry_run: If True, print what would be done without writing files.

    Returns:
        List of ClassFeature models that would be (or were) included.
    """
    raw_features = load_class_features(data_dir)
    filtered = filter_class_features(raw_features, source=source, class_name=class_name)

    if not filtered:
        print("No class features match the given filters.")
        return []

    # Sort by (class, level, name)
    filtered.sort(
        key=lambda f: (
            f.get("_className", ""),
            f.get("level", 0),
            f.get("name", ""),
        )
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

    # Build card slots from feature models (handles overflow splitting)
    max_chars = _MAX_ENTRIES_CHARS[(size, CardType.FEATURE)]
    all_slots: list = []
    for m in models:
        all_slots.extend(_slots_for_feature(m, max_chars, size))

    latex = render_document(all_slots, size, card_type=CardType.FEATURE)
    total_pages = latex.count("\\clearpage") + 1
    print(f"Found {len(models)} class features → {total_pages} page(s)")
    with open(tex_path, "w", encoding="utf-8") as fh:
        fh.write(latex)
    print(f"  ✓ {tex_path}")

    result = render_pdf(tex_path, output_dir=output_dir)
    if result:
        print(f"  ✓ {result}")
    else:
        print(f"  ✗ PDF compilation failed — check {tex_path}")

    return models


def generate_racial_features(
    data_dir: str | None = None,
    output_dir: str = "cards",
    size: CardSize = CardSize.MTG,
    source: str | None = None,
    race_name: str | None = None,
    dry_run: bool = False,
) -> list[RacialFeature]:
    """Load, filter, and render racial features to a multi-page PDF.

    Args:
        data_dir: Path to 5etools data directory.
        output_dir: Directory to write the output files.
        size: Card size (MTG or 3x5).
        source: Filter by source abbreviation (e.g. "PHB").
        race_name: Filter by race name (e.g. "Elf", "Dwarf").
        dry_run: If True, print what would be done without writing files.

    Returns:
        List of RacialFeature models that would be (or were) included.
    """
    raw_features = load_racial_features(data_dir)
    filtered = filter_racial_features(raw_features, source=source, race_name=race_name)

    if not filtered:
        print("No racial features match the given filters.")
        return []

    # Sort by (race name, trait name)
    filtered.sort(
        key=lambda f: (
            f.get("raceName", ""),
            f.get("name", ""),
        )
    )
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

    max_chars = _MAX_ENTRIES_CHARS[(size, CardType.RACIAL_FEATURE)]
    all_slots: list = []
    for m in models:
        all_slots.extend(_slots_for_racial_feature(m, max_chars, size))

    latex = render_document(all_slots, size, card_type=CardType.RACIAL_FEATURE)
    total_pages = latex.count("\\clearpage") + 1
    print(f"Found {len(models)} racial features → {total_pages} page(s)")
    with open(tex_path, "w", encoding="utf-8") as fh:
        fh.write(latex)
    print(f"  ✓ {tex_path}")

    result = render_pdf(tex_path, output_dir=output_dir)
    if result:
        print(f"  ✓ {result}")
    else:
        print(f"  ✗ PDF compilation failed — check {tex_path}")

    return models
