"""Generate spell card LaTeX files from 5etools data."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from typing import List, Optional

from .data_loader import load_spells, filter_spells, _build_path
from .models import CardSize, Components, Range, ScalingLevelDice, Spell
from .templates import render_card, render_page

try:
    from rvid.tex_runner import make_pdf_as_bytestream
except ImportError:  # pragma: no cover
    make_pdf_as_bytestream = None  # type: ignore[assignment]

# Cards per page for layout generation
_CARDS_PER_PAGE = {CardSize.MTG: 8, CardSize.THREE_BY_FIVE: 4}


def _chunk(lst: list, size: int) -> list[list]:
    """Split a list into chunks of the given size."""
    return [lst[i : i + size] for i in range(0, len(lst), size)]


def generate_pages(
    data_dir: Optional[str] = None,
    output_dir: str = "cards",
    *,
    size: CardSize = CardSize.MTG,
    source: Optional[str] = None,
    spell_class: Optional[str] = None,
    dry_run: bool = False,
) -> List[tuple[Spell, str]]:
    """Generate page layout PDFs (multiple cards per page).

    Args:
        data_dir: Path to 5etools spell data directory.
        output_dir: Directory to write page .tex files.
        size: Card size (MTG or 3×5).
        source: Filter by source (e.g. "PHB").
        spell_class: Filter by class name (e.g. "Wizard", "Paladin").
        dry_run: If True, print what would be done without writing files.

    Returns:
        List of (Spell, tex_path) tuples for all generated cards.
    """
    raw_spells = load_spells(data_dir)
    filtered = filter_spells(raw_spells, source=source, spell_class=spell_class)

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

    pdf_paths = []
    for _spell, tex_path in generated:
        base, _ = os.path.splitext(tex_path)
        pdf_path = base + ".pdf"
        pdf_paths.append(pdf_path)

    total_pdf = sum(
        1 for _s, tp in generated if render_pdf(tp, output_dir=output_dir) is not None
    )
    if total_pdf:
        print(f"Rendered {total_pdf} card(s) to PDF in {output_dir}/")

    print(
        f"Generated {len(generated)} spell references in {total_pages} page files in {output_dir}/"
    )
    return generated


def render_pdf(
    tex_path: str,
    output_dir: str = "cards",
) -> Optional[str]:
    """Render a single .tex file to PDF via rvid.tex-runner (fallback: xelatex).

    Args:
        tex_path: Path to the .tex file.
        output_dir: Output directory for PDF files.

    Returns:
        Path to the generated PDF, or None if rendering failed.
    """
    # Derive PDF path from tex path (replace .tex with .pdf in-place)
    pdf_output = tex_path.replace(".tex", ".pdf")

    pdf_dir = os.path.dirname(pdf_output)
    if pdf_dir:
        os.makedirs(pdf_dir, exist_ok=True)

    if make_pdf_as_bytestream is not None:
        try:
            with open(tex_path, "r", encoding="utf-8") as fh:
                tex_content = fh.read()

            pdf_bytes = make_pdf_as_bytestream(tex_content, [], silent=True)

            with open(pdf_output, "wb") as fh:
                fh.write(pdf_bytes)

            return pdf_output
        except RuntimeError:
            # rvid raises RuntimeError on non-zero xelatex exit even when PDF
            # is partially generated.  Fall back to direct compilation.
            pass

    # Fallback: compile via subprocess + xelatex
    tex_dir = os.path.dirname(tex_path)
    base_name = os.path.basename(tex_path).replace(".tex", "")
    tex_file = os.path.join(tex_dir, os.path.basename(tex_path))

    result = subprocess.run(
        [
            "xelatex",
            "-interaction=nonstopmode",
            "-output-directory",
            tex_dir or ".",
            tex_file,
        ],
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


def generate_spells(
    data_dir: Optional[str] = None,
    output_dir: str = "cards",
    *,
    size: CardSize = CardSize.MTG,
    source: Optional[str] = None,
    spell_class: Optional[str] = None,
    dry_run: bool = False,
) -> List[tuple[Spell, str]]:
    """Generate spell card LaTeX files.

    Args:
        data_dir: Path to 5etools spell data directory.
        output_dir: Directory to write LaTeX files.
        size: Card size (MTG or 3×5).
        source: Filter by source (e.g. "PHB").
        spell_class: Filter by class name (e.g. "Wizard", "Paladin").
        dry_run: If True, print what would be done without writing files.

    Returns:
        List of (Spell, tex_path) tuples for all generated cards.
    """
    raw_spells = load_spells(data_dir)
    filtered = filter_spells(raw_spells, source=source, spell_class=spell_class)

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

    total_pdf = sum(
        1 for _s, tp in generated if render_pdf(tp, output_dir=output_dir) is not None
    )
    if total_pdf:
        print(f"Rendered {total_pdf} card(s) to PDF in {output_dir}/")

    print(
        f"Generated {len(generated)} spell references in {total_pages} page files in {output_dir}/"
    )
    return generated
