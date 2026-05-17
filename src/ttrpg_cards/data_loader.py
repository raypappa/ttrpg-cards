"""Load spell data from 5etools JSON files."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Optional


def _source_name(source: str) -> str:
    """Convert source abbreviation to display-friendly directory name."""
    names = {
        "PHB": "Players Handbook",
        "ToA": "Tome of Adventures",
        "RMR": "Ravenloft",
        "PotA": "Planets of Thunder",
        "TftYP-DiT": "TftYP - DiT",
        "XGtE": "Xanathar's Guide",
        "TCE": "Tasha's Cauldron",
        "EGtW": "Eclectic Guide",
        "SACoR": "Strixhaven",
        "LoX": "Lost Laboratory",
        "IDRotF": "Icewind Dale",
        "SJA": "Spelljammer",
        "PlAS": "Planescape",
    }
    return names.get(source, source)


def _build_path(source: str, level: int) -> str:
    """Build a directory path for spell cards: source_name/spells/level."""
    src_name = _source_name(source)
    safe_src = src_name.replace(" ", "_")
    return f"{safe_src}/spells/{level}"


def load_spells(data_dir: Optional[str] = None) -> list[dict]:
    """Load all spell JSON files from the 5etools data directory.

    Args:
        data_dir: Path to 5etools data/spells directory. Defaults to
                  data/5etools/data/spells/ relative to project root.

    Returns:
        List of raw spell dicts from all source files.
    """
    if data_dir is None:
        base = Path(__file__).parent.parent.parent
        data_dir = os.path.join(base, "data", "5etools", "data", "spells")

    spells = []
    source_files = sorted(
        f for f in os.listdir(data_dir) if f.startswith("spells-") and f.endswith(".json")
    )
    for sf in source_files:
        path = os.path.join(data_dir, sf)
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        for spell in data.get("spell", []):
            spell["_source_file"] = sf
            spells.append(spell)
    return spells


def filter_spells(
    spells: list[dict],
    *,
    source: Optional[str] = None,
    level: Optional[int] = None,
    casting_time: Optional[str] = None,
    school: Optional[str] = None,
) -> list[dict]:
    """Filter spells by criteria.

    Args:
        spells: Raw spell dicts (from load_spells).
        source: Filter to spell source abbreviation (e.g. "PHB").
        level: Filter to spell level (0-9 or None for cantrips).
        casting_time: Filter to casting time unit (e.g. "action", "bonus", "reaction").
        school: Filter to school abbreviation (e.g. "C", "Ev").

    Returns:
        Filtered list of spell dicts.
    """
    result = spells

    if source is not None:
        result = [s for s in result if s.get("source") == source]

    if level is not None:
        result = [s for s in result if s.get("level") == level]

    if casting_time is not None:
        ct_lower = casting_time.lower()
        filtered = []
        for s in result:
            spell_time = s.get("time", [])
            for t in spell_time:
                if isinstance(t, dict) and t.get("unit", "").lower() == ct_lower:
                    filtered.append(s)
                    break
        result = filtered

    if school is not None:
        result = [s for s in result if s.get("school") == school.upper()]

    return result


def get_sources(spells: list[dict]) -> dict[str, int]:
    """Get count of spells per source.

    Returns:
        Dict mapping source abbreviation to spell count.
    """
    counts: dict[str, int] = {}
    for s in spells:
        src = s.get("source", "Unknown")
        counts[src] = counts.get(src, 0) + 1
    return counts


def get_levels(spells: list[dict]) -> dict[int, int]:
    """Get count of spells per level.

    Returns:
        Dict mapping level to spell count.
    """
    counts: dict[int, int] = {}
    for s in spells:
        lvl = s.get("level", 0)
        counts[lvl] = counts.get(lvl, 0) + 1
    return counts


def get_casting_times(spells: list[dict]) -> dict[str, int]:
    """Get count of spells per casting time.

    Returns:
        Dict mapping casting time unit to spell count.
    """
    counts: dict[str, int] = {}
    for s in spells:
        spell_time = s.get("time", [])
        for t in spell_time:
            if isinstance(t, dict):
                unit = t.get("unit", "unknown")
                counts[unit] = counts.get(unit, 0) + 1
    return counts

