"""Generate spell card LaTeX files from 5etools data."""

from __future__ import annotations

import os
import re
from typing import List, Optional

from .data_loader import load_spells, filter_spells, _build_path
from .models import CardSize, Components, Range, Spell
from .templates import render_card, render_page

# Cards per page for layout generation
_CARDS_PER_PAGE = {CardSize.MTG: 8, CardSize.THREE_BY_FIVE: 4}


def _chunk(lst: list, size: int) -> list[list]:
    """Split a list into chunks of the given size."""
    return [lst[i:i + size] for i in range(0, len(lst), size)]


def generate_pages(
    data_dir: Optional[str] = None,
    output_dir: str = "cards",
    *,
    size: CardSize = CardSize.MTG,
    source: Optional[str] = None,
    level: Optional[int] = None,
    casting_time: Optional[str] = None,
    school: Optional[str] = None,
    dry_run: bool = False,
) -> List[tuple[Spell, str]]:
    """Generate page layout PDFs (multiple cards per page).

    Args:
        data_dir: Path to 5etools spell data directory.
        output_dir: Directory to write page .tex files.
        size: Card size (MTG or 3×5).
        source: Filter by source (e.g. "PHB").
        level: Filter by level (0-9).
        casting_time: Filter by casting time (e.g. "action", "bonus").
        school: Filter by school abbreviation (e.g. "C").
        dry_run: If True, print what would be done without writing files.

    Returns:
        List of (Spell, tex_path) tuples for all generated cards.
    """
    raw_spells = load_spells(data_dir)
    filtered = filter_spells(raw_spells, source=source, level=level, casting_time=casting_time, school=school)

    if not filtered:
        print("No spells match the given filters.")
        return []

    print(f"Found {len(filtered)} spells")

    # Group by level → source → casting_time
    groups: dict[int, dict[str, dict[str, list[dict]]]] = {}
    for s in filtered:
        src = s.get("source", "Unknown")
        lvl = s.get("level", 0)
        ct = _get_casting_time_key(s)
        groups.setdefault(lvl, {}).setdefault(src, {}).setdefault(ct, []).append(s)

    cp_page = _CARDS_PER_PAGE[size]
    generated: List[tuple[Spell, str]] = []
    total_pages = 0

    for lvl in sorted(groups.keys()):
        for src in sorted(groups[lvl].keys()):
            for ct in sorted(groups[lvl][src].keys()):
                spells_in_group = groups[lvl][src][ct]
                if not spells_in_group:
                    continue

                dirname = _build_path(src, lvl)
                out_path = os.path.join(output_dir, dirname)

                # Convert to models
                models: List[Spell] = [_spell_to_model(sp) for sp in spells_in_group]

                # Split into chunks for page layout
                pages = _chunk(models, cp_page)
                total_pages += len(pages)

                for page_idx, page_spells in enumerate(pages, 1):
                    page_name = f"page_{page_idx:02d}.tex"
                    full_path = os.path.join(out_path, page_name)
                    grouping = f"{src}/{lvl}/{ct}/"

                    if dry_run:
                        print(f"  [dry run] {full_path}")
                        generated.extend((sp, full_path) for sp in page_spells)
                        continue

                    os.makedirs(out_path, exist_ok=True)

                    latex = render_page(
                        spells=page_spells,
                        size=size,
                        grouping=grouping,
                    )

                    with open(full_path, "w", encoding="utf-8") as fh:
                        fh.write(latex)

                    generated.extend((sp, full_path) for sp in page_spells)
                    if page_idx <= 2 or page_idx == len(pages):
                        print(f"  ✓ {full_path}")

    print(f"Generated {len(generated)} spell references in {total_pages} page files in {output_dir}/")
    return generated


def _compile_time_pattern() -> re.Pattern:
    return re.compile(r"^(\d+)\s+(second|minute|hour|turn|rounds?|action|bonus action|reaction|special)$", re.I)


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
            time_models.append({
                "number": t.get("number", 1),
                "unit": t.get("unit", "action"),
            })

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
            range_model["distance"] = {
                "type": dist.get("type", "feet"),
                "amount": dist.get("amount", 0),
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
            if "duration" in d and not isinstance(d["duration"], dict) and "type" not in inner:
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
        "v": False, "s": False, "m": False,
    }
    if isinstance(comp_data, dict):
        components_model["v"] = bool(comp_data.get("v"))
        components_model["s"] = bool(comp_data.get("s"))
        m_val = comp_data.get("m")
        if isinstance(m_val, dict):
            # {"text": "a diamond worth...", "cost": 5000}
            components_model["m"] = m_val.get("text", "material")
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
        scalingLevelDice=raw.get("scalingLevelDice"),
        damageInflict=raw.get("damageInflict"),
        savingThrow=raw.get("savingThrow"),
        miscTags=raw.get("miscTags"),
        areaTags=raw.get("areaTags"),
        meta=meta,
    )


def generate_spells(
    data_dir: Optional[str] = None,
    output_dir: str = "cards",
    *,
    size: CardSize = CardSize.MTG,
    source: Optional[str] = None,
    level: Optional[int] = None,
    casting_time: Optional[str] = None,
    school: Optional[str] = None,
    dry_run: bool = False,
) -> List[tuple[Spell, str]]:
    """Generate spell card LaTeX files.

    Args:
        data_dir: Path to 5etools spell data directory.
        output_dir: Directory to write LaTeX files.
        size: Card size (MTG or 3×5).
        source: Filter by source (e.g. "PHB").
        level: Filter by level (0-9).
        casting_time: Filter by casting time (e.g. "action", "bonus").
        school: Filter by school abbreviation (e.g. "C").
        dry_run: If True, print what would be done without writing files.

    Returns:
        List of (Spell, tex_path) tuples for all generated cards.
    """
    raw_spells = load_spells(data_dir)
    filtered = filter_spells(raw_spells, source=source, level=level, casting_time=casting_time, school=school)

    if not filtered:
        print("No spells match the given filters.")
        return []

    print(f"Found {len(filtered)} spells")

    # Group by level → source → casting_time for directory structure
    groups: dict[int, dict[str, dict[str, list[dict]]]] = {}
    for s in filtered:
        src = s.get("source", "Unknown")
        lvl = s.get("level", 0)
        ct = _get_casting_time_key(s)
        groups.setdefault(lvl, {}).setdefault(src, {}).setdefault(ct, []).append(s)

    generated: List[tuple[Spell, str]] = []

    for lvl in sorted(groups.keys()):
        for src in sorted(groups[lvl].keys()):
            for ct in sorted(groups[lvl][src].keys()):
                spells_in_group = groups[lvl][src][ct]
                if not spells_in_group:
                    continue

                dirname = _build_path(src, lvl)
                out_path = os.path.join(output_dir, dirname)

                if dry_run:
                    for i, sp in enumerate(spells_in_group, 1):
                        model = _spell_to_model(sp)
                        tex_name = f"spell_{i:04d}_{re.sub(r'[^A-Za-z0-9]', '_', model.name)}.tex"
                        full_path = os.path.join(out_path, tex_name)
                        generated.append((model, full_path))
                        if i <= 3 or i == len(spells_in_group):
                            print(f"  [dry run] {full_path}")
                    continue

                os.makedirs(out_path, exist_ok=True)

                for i, sp in enumerate(spells_in_group, 1):
                    model = _spell_to_model(sp)
                    tex_name = f"spell_{i:04d}_{re.sub(r'[^A-Za-z0-9]', '_', model.name)}.tex"
                    full_path = os.path.join(out_path, tex_name)

                    latex = render_card(
                        spell=model,
                        size=size,
                        casting_time=ct,
                        index=i,
                        total=len(spells_in_group),
                        grouping=f"{src}/{lvl}/{ct}/",
                    )

                    with open(full_path, "w", encoding="utf-8") as fh:
                        fh.write(latex)

                    generated.append((model, full_path))
                    if i <= 3 or i == len(spells_in_group):
                        print(f"  ✓ {full_path}")

    print(f"Generated {len(generated)} card files in {output_dir}/")
    return generated
