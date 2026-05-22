"""Text helpers for TTRPG card generation.

Retained after Jinja2 → PyLaTeX migration:
- LaTeX escaping / 5etools tag stripping
- Font-metric-based effective char count (for overflow splitting)
- Prerequisite / ability score formatters for feat cards
- Feat entry flattener (deeply nested 5etools structure)
- Source name mapping
"""

from __future__ import annotations

import functools
import os

from fontTools.ttLib import TTFont


# ── Source name mapping ───────────────────────────────────────────────────────

_SOURCE_NAMES = {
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

_ABILITY_NAMES = {
    "str": "Strength",
    "dex": "Dexterity",
    "con": "Constitution",
    "int": "Intelligence",
    "wis": "Wisdom",
    "cha": "Charisma",
}


# ── LaTeX escaping / 5etools tag stripping ────────────────────────────────────


def _escape_latex(text: str) -> str:
    """Escape LaTeX special characters."""
    replacements = {
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
        "{": r"\{",
        "}": r"\}",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
        "\\": r"\textbackslash{}",
    }
    for bad, good in replacements.items():
        text = text.replace(bad, good)
    return text


def _strip_5etools_tags(text: str) -> str:
    """Remove 5etools {@tag content} markup from raw text, keeping display text.

    Works by repeatedly stripping innermost (non-nested) {@...} tags,
    extracting the last pipe-delimited segment as the display value.
    Runs on raw text BEFORE LaTeX escaping.
    """
    import re

    pattern = re.compile(r"\{@[^{}]*\}")

    def _extract(m: re.Match) -> str:  # type: ignore[type-arg]
        inner = m.group(0)[1:-1]  # strip outer { }
        parts = inner.split("|")
        first = parts[0]
        if first.startswith("@filter"):
            return first.split(None, 1)[-1].strip()
        display = (
            parts[-1].strip() if len(parts) > 1 else first.split(None, 1)[-1].strip()
        )
        return display

    prev = None
    while prev != text:
        prev = text
        text = pattern.sub(_extract, text)

    return text


# ── Font metrics for width-based entry splitting ─────────────────────────────

_FONT_DIR = os.path.expanduser("/usr/share/fonts/opentype/opendyslexic")
_FONT_PATH = os.path.join(_FONT_DIR, "OpenDyslexic-Regular.otf")


@functools.lru_cache(maxsize=1)
def _get_glyph_advances() -> dict[str, float]:
    """Load glyph advance widths in ems from the OpenDyslexic font."""
    font = TTFont(_FONT_PATH)
    cmap = font.getBestCmap()
    upem = font["head"].unitsPerEm  # type: ignore[attr-defined]  # ty: ignore[unresolved-attribute]
    hmtx = font["hmtx"]  # type: ignore[index]
    advances: dict[str, float] = {}
    for char_code, glyph_name in cmap.items():  # type: ignore[union-attr]  # ty: ignore[unresolved-attribute]
        advances[chr(char_code)] = hmtx[glyph_name][0] / upem
    if " " not in advances:
        advances[" "] = 0.3
    return advances


@functools.lru_cache(maxsize=1)
def _font_avg_advance() -> float:
    """Average glyph advance weighted by actual spell-text character frequency."""
    # Across 344,829 characters from all PHB spells, the mean width is 0.5373em
    return 0.5373


def _un_escape_latex(text: str) -> str:
    """Reverse _escape_latex to get plain text for width measurement."""
    for esc, char in [
        (r"\textasciitilde{}", "~"),
        (r"\textasciicircum{}", "^"),
        (r"\textbackslash{}", "\\"),
        (r"\&", "&"),
        (r"\%", "%"),
        (r"\$", "$"),
        (r"\#", "#"),
        (r"\_", "_"),
        (r"\{", "{"),
        (r"\}", "}"),
    ]:
        text = text.replace(esc, char)
    return text


def _effective_char_count(text: str) -> float:
    """Return character count adjusted for glyph widths.

    Measures total rendered glyph width relative to the font's average,
    so wide characters (W, M) contribute more than narrow ones (i, l).
    """
    plain = _un_escape_latex(text)
    if not plain:
        return 0.0
    glyphs = _get_glyph_advances()
    total = sum(glyphs.get(ch, 0.5) for ch in plain)
    return total / _font_avg_advance()


# ── Feat / feature entry helpers ─────────────────────────────────────────────


def _format_prerequisite(prereq: list) -> str:  # type: ignore[type-arg]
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


def _format_ability(ability: list) -> str:  # type: ignore[type-arg]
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
                            _ABILITY_NAMES.get(s, s.capitalize()) for s in from_list
                        )
                        parts.append(f"+{amount} to {names}")
            else:
                for abil, val in a.items():
                    if val == 1:
                        parts.append(
                            f"+1 {_ABILITY_NAMES.get(abil, abil.capitalize())}"
                        )
    return "; ".join(parts)


def _flatten_feat_entries(entries: list) -> list[str]:  # type: ignore[type-arg]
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
                            result.extend(_flatten_feat_entries([name]))
                        if item_entries:
                            result.extend(_flatten_feat_entries(item_entries))
            elif etype == "section":
                result.extend(_flatten_feat_entries(entry.get("entries", [])))
            elif etype == "entries":
                name = entry.get("name", "")
                if name:
                    result.extend(_flatten_feat_entries([name]))
                result.extend(_flatten_feat_entries(entry.get("entries", [])))
            elif etype == "item":
                name = entry.get("name", "")
                if name:
                    result.extend(_flatten_feat_entries([name]))
                result.extend(_flatten_feat_entries(entry.get("entries", [])))
            elif etype == "table":
                caption = entry.get("caption", "")
                if caption:
                    result.append(f"See {caption}")
            elif etype == "ability":
                result.extend(_flatten_feat_entries(entry.get("entries", [])))
            elif etype == "inset":
                result.extend(_flatten_feat_entries(entry.get("entries", [])))
            elif etype == "refSubclassFeature":
                ref = entry.get("subclassFeature", "")
                if ref:
                    name_part = ref.split("|")[0] if "|" in ref else ref
                    result.append(f"[{name_part}]")
            elif etype in ("abilityDc", "abilityAttackMod"):
                pass
    return result
