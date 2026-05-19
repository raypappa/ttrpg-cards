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


def _load_class_index(data_dir: str) -> dict[str, set[str]]:
    """Build a mapping of spell name → set of class names from sources.json.

    Args:
        data_dir: Path to 5etools data/spells directory.

    Returns:
        Dict mapping spell name to a set of class names that can cast it.
    """
    sources_path = os.path.join(data_dir, "sources.json")
    if not os.path.exists(sources_path):
        return {}

    with open(sources_path, encoding="utf-8") as fh:
        sources_data = json.load(fh)

    index: dict[str, set[str]] = {}
    for _src, spells_by_name in sources_data.items():
        for spell_name, spell_meta in spells_by_name.items():
            classes = {
                c["name"] for c in spell_meta.get("class", []) if isinstance(c, dict)
            }
            if classes:
                index.setdefault(spell_name, set()).update(classes)

    return index


def load_spells(data_dir: Optional[str] = None) -> list[dict]:
    """Load all spell JSON files from the 5etools data directory.

    Also attaches a ``_classes`` key to each spell dict (set of class name
    strings) sourced from ``sources.json``.

    Args:
        data_dir: Path to 5etools data/spells directory. Defaults to
                  data/5etools/data/spells/ relative to project root.

    Returns:
        List of raw spell dicts from all source files.
    """
    if data_dir is None:
        base = Path(__file__).parent.parent.parent
        data_dir = os.path.join(base, "data", "5etools", "data", "spells")

    class_index = _load_class_index(data_dir)

    spells = []
    source_files = sorted(
        f
        for f in os.listdir(data_dir)
        if f.startswith("spells-") and f.endswith(".json")
    )
    for sf in source_files:
        path = os.path.join(data_dir, sf)
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        for spell in data.get("spell", []):
            spell["_source_file"] = sf
            spell["_classes"] = class_index.get(spell.get("name", ""), set())
            spells.append(spell)
    return spells


def filter_spells(
    spells: list[dict],
    *,
    source: Optional[str] = None,
    spell_class: Optional[str] = None,
) -> list[dict]:
    """Filter spells by source and/or class.

    Args:
        spells: Raw spell dicts (from load_spells).
        source: Filter to spell source abbreviation (e.g. "PHB").
        spell_class: Filter to class name (e.g. "Wizard", "Paladin").
                     Case-insensitive.

    Returns:
        Filtered list of spell dicts.
    """
    result = spells

    if source is not None:
        result = [s for s in result if s.get("source") == source]

    if spell_class is not None:
        cls_lower = spell_class.lower()
        result = [
            s
            for s in result
            if any(c.lower() == cls_lower for c in s.get("_classes", set()))
        ]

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


def get_classes(spells: list[dict]) -> dict[str, int]:
    """Get count of spells per class.

    Returns:
        Dict mapping class name to spell count.
    """
    counts: dict[str, int] = {}
    for s in spells:
        for cls in s.get("_classes", set()):
            counts[cls] = counts.get(cls, 0) + 1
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


# ── Feat loading ─────────────────────────────────────────────────────────────


def load_feats(data_dir: str | None = None) -> list[dict]:
    """Load feat data from the 5etools feats.json file.

    Args:
        data_dir: Path to 5etools data directory. Defaults to
                  data/5etools/data/ relative to project root.

    Returns:
        List of raw feat dicts from feats.json.
    """
    if data_dir is None:
        base = Path(__file__).parent.parent.parent
        data_dir = os.path.join(base, "data", "5etools", "data")

    path = os.path.join(data_dir, "feats.json")
    if not os.path.exists(path):
        return []

    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)

    return data.get("feat", [])


def filter_feats(
    feats: list[dict],
    *,
    source: str | None = None,
) -> list[dict]:
    """Filter feats by source.

    Args:
        feats: Raw feat dicts (from load_feats).
        source: Filter to feat source abbreviation (e.g. "PHB").

    Returns:
        Filtered list of feat dicts.
    """
    if source is not None:
        return [f for f in feats if f.get("source") == source]
    return feats


def get_feat_sources(feats: list[dict]) -> dict[str, int]:
    """Get count of feats per source.

    Returns:
        Dict mapping source abbreviation to feat count.
    """
    counts: dict[str, int] = {}
    for f in feats:
        src = f.get("source", "Unknown")
        counts[src] = counts.get(src, 0) + 1
    return counts


# ── Class feature loading ──────────────────────────────────────────────────────


def load_class_features(data_dir: str | None = None) -> list[dict]:
    """Load class feature data from all 5etools class JSON files.

    Args:
        data_dir: Path to 5etools data directory. Defaults to
                  data/5etools/data/ relative to project root.

    Returns:
        List of raw class feature dicts (both classFeature and subclassFeature),
        with ``_className`` and ``_classSource`` attached.
    """
    if data_dir is None:
        base = Path(__file__).parent.parent.parent
        data_dir = os.path.join(base, "data", "5etools", "data")

    class_dir = os.path.join(data_dir, "class")
    if not os.path.isdir(class_dir):
        return []

    features: list[dict] = []
    for fname in sorted(os.listdir(class_dir)):
        if not fname.startswith("class-") or not fname.endswith(".json"):
            continue
        if fname.startswith("fluff-") or fname in ("index.json", "foundry.json"):
            continue
        path = os.path.join(class_dir, fname)
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)

        for feat in data.get("classFeature", []):
            feat["_className"] = feat.get("className", "")
            feat["_classSource"] = feat.get("classSource", "")
            features.append(feat)

        for feat in data.get("subclassFeature", []):
            feat["_className"] = feat.get("className", "")
            feat["_classSource"] = feat.get("classSource", "")
            feat["subclassName"] = feat.get("subclassShortName", "")
            features.append(feat)

    return features


def filter_class_features(
    features: list[dict],
    *,
    source: str | None = None,
    class_name: str | None = None,
) -> list[dict]:
    """Filter class features by source and/or class name.

    Args:
        features: Raw feature dicts (from load_class_features).
        source: Filter to feature source abbreviation (e.g. "PHB").
        class_name: Filter to class name (e.g. "Wizard", "Paladin").
                    Case-insensitive.

    Returns:
        Filtered list of feature dicts.
    """
    result = features

    if source is not None:
        result = [f for f in result if f.get("source") == source]

    if class_name is not None:
        cls_lower = class_name.lower()
        result = [f for f in result if f.get("_className", "").lower() == cls_lower]

    return result


def get_feature_sources(features: list[dict]) -> dict[str, int]:
    """Get count of class features per source.

    Returns:
        Dict mapping source abbreviation to feature count.
    """
    counts: dict[str, int] = {}
    for f in features:
        src = f.get("source", "Unknown")
        counts[src] = counts.get(src, 0) + 1
    return counts


def get_feature_classes(features: list[dict]) -> dict[str, int]:
    """Get count of class features per class.

    Returns:
        Dict mapping class name to feature count.
    """
    counts: dict[str, int] = {}
    for f in features:
        cls = f.get("_className", "Unknown")
        counts[cls] = counts.get(cls, 0) + 1
    return counts


# ── Racial feature loading ──────────────────────────────────────────────────────


_SKIP_RACIAL_ENTRY_NAMES = {
    "Age",
    "Alignment",
    "Size",
    "Languages",
    "Language",
    "Creature Type",
}


def _extract_racial_traits(race: dict) -> list[dict]:
    """Extract individual racial traits from a race dict's entries.

    Each entry with a ``name`` and ``entries`` field becomes a separate trait.
    Generic descriptive entries (Age, Alignment, Size, Languages) are skipped.
    """
    traits: list[dict] = []
    race_name = race.get("name", "Unknown Race")
    race_source = race.get("source", "")
    for entry in race.get("entries", []):
        if not isinstance(entry, dict):
            continue
        name = entry.get("name", "")
        if not name:
            continue
        if name in _SKIP_RACIAL_ENTRY_NAMES:
            continue
        sub_entries = entry.get("entries", [])
        if not sub_entries:
            continue
        traits.append(
            {
                "name": name,
                "raceName": race_name,
                "raceSource": race_source,
                "source": race.get("source", ""),
                "page": race.get("page", 0),
                "srd": race.get("srd", False),
                "basicRules": race.get("basicRules", False),
                "entries": sub_entries,
                "hasFluffImages": race.get("hasFluffImages", False),
            }
        )
    return traits


def load_racial_features(data_dir: str | None = None) -> list[dict]:
    """Load racial feature data from the 5etools races.json file.

    Extracts individual racial traits from each race's entries.
    Each trait becomes a separate feature card.

    Args:
        data_dir: Path to 5etools data directory. Defaults to
                  data/5etools/data/ relative to project root.

    Returns:
        List of raw racial feature dicts.
    """
    if data_dir is None:
        base = Path(__file__).parent.parent.parent
        data_dir = os.path.join(base, "data", "5etools", "data")

    path = os.path.join(data_dir, "races.json")
    if not os.path.exists(path):
        return []

    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)

    features: list[dict] = []
    for race in data.get("race", []):
        features.extend(_extract_racial_traits(race))
    return features


def filter_racial_features(
    features: list[dict],
    *,
    source: str | None = None,
    race_name: str | None = None,
) -> list[dict]:
    """Filter racial features by source and/or race name.

    Args:
        features: Raw racial feature dicts (from load_racial_features).
        source: Filter to source abbreviation (e.g. "PHB").
        race_name: Filter to race name (e.g. "Elf", "Dwarf").
                   Case-insensitive.

    Returns:
        Filtered list of racial feature dicts.
    """
    result = features

    if source is not None:
        result = [f for f in result if f.get("source") == source]

    if race_name is not None:
        rn_lower = race_name.lower()
        result = [f for f in result if f.get("raceName", "").lower() == rn_lower]

    return result


def get_racial_feature_sources(features: list[dict]) -> dict[str, int]:
    """Get count of racial features per source.

    Returns:
        Dict mapping source abbreviation to racial feature count.
    """
    counts: dict[str, int] = {}
    for f in features:
        src = f.get("source", "Unknown")
        counts[src] = counts.get(src, 0) + 1
    return counts


def get_races(features: list[dict]) -> dict[str, int]:
    """Get count of racial features per race name.

    Returns:
        Dict mapping race name to feature count.
    """
    counts: dict[str, int] = {}
    for f in features:
        race = f.get("raceName", "Unknown")
        counts[race] = counts.get(race, 0) + 1
    return counts
