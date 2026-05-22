"""Feat formatting helpers: prerequisite display, ability score increases,
entry flattening, and shared name mappings."""

from __future__ import annotations


# ── Name mappings ─────────────────────────────────────────────────────────────

SOURCE_NAMES: dict[str, str] = {
    "PHB": "Player's Handbook",
    "XGE": "Xanathar's Guide to Everything",
    "TCE": "Tasha's Cauldron of Everything",
    "DSotDQ": "Dragonlance: Shadow of the Dragon Queen",
    "BGG": "Bigby Presents: Glory of the Giants",
    "SatO": "Spelljammer: Adventures in Space",
    "FTD": "Fizban's Treasury of Dragons",
    "ERLW": "Eberron: Rising from the Last War",
    "PSK": "Plane Shift: Kaladesh",
    "SCC": "Strixhaven: A Curriculum of Chaos",
    "BMT": "The Book of Many Things",
    "MTF": "Mordenkainen's Tome of Foes",
    "PSX": "Plane Shift: Ixalan",
}

_ABILITY_NAMES: dict[str, str] = {
    "str": "Strength",
    "dex": "Dexterity",
    "con": "Constitution",
    "int": "Intelligence",
    "wis": "Wisdom",
    "cha": "Charisma",
}


# ── Feat prerequisite / ability formatters ────────────────────────────────────


def format_prerequisite(prereq: list) -> str:  # type: ignore[type-arg]
    """Format a feat prerequisite list into a display string."""
    parts = []
    for p in prereq:
        if isinstance(p, dict):
            if "other" in p:
                parts.append(str(p["other"]))
            elif "level" in p:
                level = p["level"]
                if isinstance(level, dict):
                    cls_name = level.get("class", {}).get("name", "")
                    lvl = level.get("level", "")
                    parts.append(f"{cls_name} {lvl}+")
                else:
                    parts.append(f"Level {level}+")
            elif "race" in p:
                for r in p["race"]:
                    if isinstance(r, dict):
                        name = r.get("name", "")
                        subrace = r.get("subrace", "")
                        if subrace and subrace != name:
                            parts.append(f"{subrace} {name}")
                        else:
                            parts.append(name.capitalize())
            elif "ability" in p:
                for a in p["ability"]:
                    if isinstance(a, dict):
                        for abil, val in a.items():
                            abil_name = _ABILITY_NAMES.get(abil, abil.capitalize())
                            parts.append(f"{abil_name} {val}+")
            elif "proficiency" in p:
                for prof in p["proficiency"]:
                    if isinstance(prof, dict):
                        for k, v in prof.items():
                            parts.append(f"{v.title()} proficiency")
            elif "spellcasting" in p or "spellcastingFeature" in p:
                parts.append("Spellcasting ability")
            elif "spellcasting2020" in p:
                parts.append("Spellcasting ability")
            elif "campaign" in p:
                camps = p["campaign"]
                if isinstance(camps, list):
                    for c in camps:
                        parts.append(f"Campaign: {c}")
            elif "feat" in p:
                for f in p["feat"]:
                    display = f.split("|")[-1] if isinstance(f, str) else str(f)
                    parts.append(display.title())
            elif "background" in p:
                for b in p["background"]:
                    if isinstance(b, dict):
                        parts.append(b.get("name", ""))
    return "; ".join(parts)


def format_ability(ability: list) -> str:  # type: ignore[type-arg]
    """Format a feat ability score increase into a display string."""
    parts = []
    for a in ability:
        if isinstance(a, dict):
            if "choose" in a:
                choose = a["choose"]
                if isinstance(choose, dict):
                    amount = choose.get("amount", 1)
                    from_list = choose.get("from", [])
                    if len(from_list) == 6:
                        parts.append(f"+{amount} to any ability score")
                    elif len(from_list) == 2:
                        first = _ABILITY_NAMES.get(
                            from_list[0], from_list[0].capitalize()
                        )
                        second = _ABILITY_NAMES.get(
                            from_list[1], from_list[1].capitalize()
                        )
                        parts.append(f"+{amount} to {first} or {second}")
                    else:
                        names = ", ".join(
                            _ABILITY_NAMES.get(s, s.capitalize())
                            for s in from_list  # type: ignore[arg-type]
                        )
                        parts.append(f"+{amount} to {names}")
            else:
                for abil, val in a.items():
                    if val == 1:
                        parts.append(
                            f"+1 {_ABILITY_NAMES.get(abil, abil.capitalize())}"
                        )
    return "; ".join(parts)


# ── Feat entry flattener ──────────────────────────────────────────────────────


def flatten_feat_entries(entries: list) -> list[str]:  # type: ignore[type-arg]
    """Recursively flatten feat entries, extracting plain text strings.

    Handles nested structures: list items, section blocks, item blocks,
    table entries (condensed), and raw strings.
    """
    result: list[str] = []
    for entry in entries:
        if isinstance(entry, str):
            result.append(entry)
        elif isinstance(entry, dict):
            etype = entry.get("type", "")
            if etype == "list":
                items = entry.get("items", [])
                for item in items:
                    if isinstance(item, str):
                        result.append(item)
                    elif isinstance(item, dict):
                        name = item.get("name", "")
                        item_entries = item.get("entries", [])
                        if name:
                            result.extend(flatten_feat_entries([name]))
                        if item_entries:
                            result.extend(flatten_feat_entries(item_entries))
            elif etype == "section":
                result.extend(flatten_feat_entries(entry.get("entries", [])))
            elif etype == "entries":
                name = entry.get("name", "")
                if name:
                    result.extend(flatten_feat_entries([name]))
                result.extend(flatten_feat_entries(entry.get("entries", [])))
            elif etype == "item":
                name = entry.get("name", "")
                if name:
                    result.extend(flatten_feat_entries([name]))
                result.extend(flatten_feat_entries(entry.get("entries", [])))
            elif etype == "table":
                caption = entry.get("caption", "")
                if caption:
                    result.append(f"See {caption}")
            elif etype == "ability":
                result.extend(flatten_feat_entries(entry.get("entries", [])))
            elif etype == "inset":
                result.extend(flatten_feat_entries(entry.get("entries", [])))
            elif etype == "refSubclassFeature":
                ref = entry.get("subclassFeature", "")
                if ref:
                    name_part = ref.split("|")[0] if "|" in ref else ref
                    result.append(f"[{name_part}]")
            elif etype in ("abilityDc", "abilityAttackMod"):
                pass
    return result
