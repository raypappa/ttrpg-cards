"""LaTeX template engine for rendering spell cards."""

from __future__ import annotations

import functools
import os
from typing import TYPE_CHECKING, List, Optional

from fontTools.ttLib import TTFont
from jinja2 import Environment, FileSystemLoader

from ..models import CardSize, CardType, Spell, Feat, ClassFeature, RacialFeature

if TYPE_CHECKING:
    pass

# ── Jinja2 env ───────────────────────────────────────────────────────────────

_templates_dir = os.path.dirname(__file__)
_jinja_env = Environment(
    loader=FileSystemLoader(_templates_dir),
    block_start_string="<%",
    block_end_string="%>",
    variable_start_string="<<",
    variable_end_string=">>",
    comment_start_string="##",
    comment_end_string="##",
    trim_blocks=True,
    lstrip_blocks=True,
)

# ── Helper filters ────────────────────────────────────────────────────────────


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
        # {@tag display} or {@tag ref|display} — last segment is display text
        parts = inner.split("|")
        # {@filter displayText|filterType|param=value...}
        # Display is the first argument after @filter, not the last segment
        first = parts[0]
        if first.startswith("@filter"):
            return first.split(None, 1)[-1].strip()
        # For all other tags: last segment is display
        display = (
            parts[-1].strip() if len(parts) > 1 else first.split(None, 1)[-1].strip()
        )
        return display

    prev = None
    while prev != text:
        prev = text
        text = pattern.sub(_extract, text)

    return text


def _clean_entries(entries: List[str]) -> str:
    """Clean spell entries: strip 5etools markup, escape LaTeX, merge into paragraph."""
    import re

    lines = []
    for entry in entries:
        # Strip tags first on raw text, then escape LaTeX special chars
        cleaned = _strip_5etools_tags(entry)
        cleaned = _escape_latex(cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        if cleaned:
            lines.append(cleaned)
    return "  ".join(lines)


# Register filters
_jinja_env.filters["escape_latex"] = _escape_latex
_jinja_env.filters["clean_entries"] = _clean_entries
_jinja_env.filters["escape_latex_list"] = lambda lst: " ".join(
    f"\\textbf{{{_escape_latex(str(x))}}}" for x in lst
)

# ── Font metrics for width-based entry splitting ─────────────────────────────

_FONT_DIR = os.path.expanduser("/usr/share/fonts/opentype/opendyslexic")
_FONT_PATH = os.path.join(_FONT_DIR, "OpenDyslexic-Regular.otf")


@functools.lru_cache(maxsize=1)
def _get_glyph_advances() -> dict[str, float]:
    """Load glyph advance widths in ems from the OpenDyslexic font."""
    font = TTFont(_FONT_PATH)
    cmap = font.getBestCmap()
    upem = font["head"].unitsPerEm
    hmtx = font["hmtx"]
    advances = {}
    for char_code, glyph_name in cmap.items():
        advances[chr(char_code)] = hmtx[glyph_name][0] / upem
    if " " not in advances:
        advances[" "] = 0.3
    return advances


@functools.lru_cache(maxsize=1)
def _font_avg_advance() -> float:
    """Average glyph advance weighted by actual spell-text character frequency."""
    # Across 344,829 characters from all PHB spells, the mean width is 0.5373em
    # (vs 0.6139em for unweighted ASCII average — narrow chars like space,
    # 'i', 'l', 't' are far more common in English than in the ASCII set).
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


def _map_plain_to_escaped(escaped: str, plain_idx: int) -> int:
    """Map a character position in plain text to the corresponding position in escaped text."""
    pi = 0
    ei = 0
    while ei < len(escaped) and pi < plain_idx:
        if escaped[ei : ei + 18] == r"\textasciicircum{}":
            ei += 18
        elif escaped[ei : ei + 17] == r"\textasciitilde{}":
            ei += 17
        elif escaped[ei : ei + 14] == r"\textbackslash{}":
            ei += 14
        elif escaped[ei : ei + 2] in (r"\&", r"\%", r"\$", r"\#", r"\_", r"\{", r"\}"):
            ei += 2
        else:
            ei += 1
        pi += 1
    return ei


# ── Template paths ───────────────────────────────────────────────────────────

# One template per size — casting time only affects the displayed text, not layout
UNIFIED_TEMPLATE: dict[CardSize, str] = {
    CardSize.MTG: "spells/spell_card_mtg.tex.jinja2",
    CardSize.THREE_BY_FIVE: "spells/spell_card_3x5.tex.jinja2",
}

# Page templates: all cards on one page
_PAGE_TEMPLATE_MTG = "pages/cards_8_mtg.tex.jinja2"
_PAGE_TEMPLATE_3X5 = "pages/cards_4_3x5.tex.jinja2"

# Card interior templates (render inside the generic tcolorbox frame)
# Keyed by (CardSize, card_type) — card_type distinguishes layout variants.
_INTERIOR_TEMPLATES: dict[tuple[CardSize, CardType], str] = {
    (CardSize.MTG, CardType.SPELL): "spells/card_interior_spell.tex.jinja2",
    (
        CardSize.MTG,
        CardType.SPELL_WITH_MATERIAL,
    ): "spells/card_interior_spell_has_component.tex.jinja2",
    (CardSize.THREE_BY_FIVE, CardType.SPELL): "spells/card_interior_spell.tex.jinja2",
    (
        CardSize.THREE_BY_FIVE,
        CardType.SPELL_WITH_MATERIAL,
    ): "spells/card_interior_spell_has_component.tex.jinja2",
    (CardSize.MTG, CardType.FEAT): "feats/card_interior_feat.tex.jinja2",
    (CardSize.THREE_BY_FIVE, CardType.FEAT): "feats/card_interior_feat.tex.jinja2",
    (CardSize.MTG, CardType.FEATURE): "features/card_interior_feature.tex.jinja2",
    (
        CardSize.THREE_BY_FIVE,
        CardType.FEATURE,
    ): "features/card_interior_feature.tex.jinja2",
    (
        CardSize.MTG,
        CardType.RACIAL_FEATURE,
    ): "features/card_interior_racial_feature.tex.jinja2",
    (
        CardSize.THREE_BY_FIVE,
        CardType.RACIAL_FEATURE,
    ): "features/card_interior_racial_feature.tex.jinja2",
}

# Feat card templates (single card per page)
_FEAT_UNIFIED_TEMPLATE: dict[CardSize, str] = {
    CardSize.MTG: "feats/feat_card_mtg.tex.jinja2",
    CardSize.THREE_BY_FIVE: "feats/feat_card_3x5.tex.jinja2",
}

# Feat page templates (multi-card per page)
_FEAT_PAGE_TEMPLATE_MTG = "pages/cards_8_mtg_feat.tex.jinja2"
_FEAT_PAGE_TEMPLATE_3X5 = "pages/cards_4_3x5_feat.tex.jinja2"

_FEATURE_PAGE_TEMPLATE_MTG = "pages/cards_8_mtg_feature.tex.jinja2"
_FEATURE_PAGE_TEMPLATE_3X5 = "pages/cards_4_3x5_feature.tex.jinja2"

_RACIAL_FEATURE_PAGE_TEMPLATE_MTG = "pages/cards_8_mtg_racial_feature.tex.jinja2"
_RACIAL_FEATURE_PAGE_TEMPLATE_3X5 = "pages/cards_4_3x5_racial_feature.tex.jinja2"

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


def _format_prerequisite(prereq: list) -> str:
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
                    # feat format: "name|source|display"
                    display = f.split("|")[-1] if isinstance(f, str) else str(f)
                    parts.append(display.title())
            elif "background" in p:
                for b in p["background"]:
                    if isinstance(b, dict):
                        parts.append(b.get("name", ""))
    return "; ".join(parts)


def _format_ability(ability: list) -> str:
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


def _format_race_line(feature: RacialFeature) -> str:
    """Format a racial feature's race line for display on a card."""
    return feature.raceName


def _format_class_line(feature: ClassFeature) -> str:
    """Format a class feature's class/level line for display on a card."""
    if feature.subclassName:
        return (
            f"{feature.className} ({feature.subclassName}) \u2014 Level {feature.level}"
        )
    return f"{feature.className} \u2014 Level {feature.level}"


def _flatten_feat_entries(entries: list) -> list[str]:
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
                        # item with name + entries
                        name = item.get("name", "")
                        item_entries = item.get("entries", [])
                        if name:
                            result.extend(_flatten_feat_entries([name]))
                        if item_entries:
                            result.extend(_flatten_feat_entries(item_entries))
            elif etype == "section":
                result.extend(_flatten_feat_entries(entry.get("entries", [])))
            elif etype == "entries":
                # May have a name and sub-entries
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


def get_template_path(casting_time: str, size: CardSize) -> str:
    """Return the Jinja2 template filename for the given size.

    Note: casting_time is ignored — it only affects displayed text, not layout.
    """
    return UNIFIED_TEMPLATE.get(size, UNIFIED_TEMPLATE[CardSize.MTG])


def get_page_template_path(size: CardSize) -> str:
    """Return the page layout template for the given size."""
    if size == CardSize.MTG:
        return _PAGE_TEMPLATE_MTG
    return _PAGE_TEMPLATE_3X5


def get_available_casting_times() -> List[str]:
    """Return list of known casting times (valid text values for display)."""
    return ["action", "bonus action", "reaction", "minute", "hour", "special"]


def get_available_sizes() -> List[CardSize]:
    """Return list of available size enums."""
    return list(CardSize)


# ── Rendering ────────────────────────────────────────────────────────────────


def render_card(
    spell: Spell,
    size: CardSize,
    casting_time: Optional[str] = None,
    index: int = 0,
    total: int = 0,
    grouping: str = "",
) -> str:
    """Render a single spell card LaTeX document.

    Args:
        spell: The spell model to render.
        size: Card size (MTG or 3×5).
        casting_time: Casting time template to use.
        index: 1-based card index within its grouping.
        total: Total cards in grouping.
        grouping: Directory grouping string.

    Returns:
        Complete LaTeX document as a string.
    """
    ct = casting_time or spell.display_time().lower()
    template_name = get_template_path(ct, size)

    source_map = {
        "PHB": "Players Handbook",
        "ToA": "Tome of Adventures",
        "RMR": "Ravenloft",
        "PotA": "Planets of Thunder",
        "TftYP-DiT": "TftYP - DiT",
    }
    source_display = source_map.get(spell.source, spell.source)
    latex_entries = _clean_entries(spell.entries)

    m_text = ""
    comp_data = spell.components
    if isinstance(comp_data.m, str) and comp_data.m not in ("", "false"):
        m_text = comp_data.m

    # Build bottom-bar text: "1st level Abjuration" or "Cantrip"
    if spell.level == 0:
        level_bar = spell.school_display()
    else:
        suffix = (
            "st"
            if spell.level == 1
            else "nd"
            if spell.level == 2
            else "rd"
            if spell.level == 3
            else "th"
        )
        level_bar = f"{spell.level}{suffix} level {spell.school_display()}"

    return _jinja_env.get_template(template_name).render(
        spell=spell,
        font_path=os.path.expanduser("/usr/share/fonts/opentype/opendyslexic"),
        name=_escape_latex(spell.name),
        level_label=spell.level_display(),
        level_display=level_bar,
        school_display=_escape_latex(spell.school_display()),
        casting_time=_escape_latex(spell.display_time()),
        range_display=_escape_latex(spell.display_range()),
        components=_escape_latex(spell.components.display()),
        material_components=_escape_latex(m_text) if m_text else "",
        duration_display=_escape_latex(
            spell.duration[0].display() if spell.duration else "Special"
        ),
        entries=latex_entries,
        source_display=_escape_latex(source_display),
        page=spell.page,
        index=index,
        total=total,
        grouping=grouping,
    )


class _SlotProxy:
    """Attribute-access wrapper around a slot dict for use in Jinja2 templates."""

    def __init__(self, d: dict) -> None:
        self._d = d

    def __getattr__(self, item: str) -> str:
        try:
            return self._d[item]
        except KeyError:
            raise AttributeError(item)


def _spell_to_slot(sp: Spell, size: CardSize = CardSize.MTG) -> _SlotProxy:
    """Convert a Spell model to a template slot dict with pre-rendered card interior."""

    def _level_bar(s: Spell) -> str:
        if s.level == 0:
            return s.school_display()
        suffix = (
            "st"
            if s.level == 1
            else "nd"
            if s.level == 2
            else "rd"
            if s.level == 3
            else "th"
        )
        return f"{s.level}{suffix} level {s.school_display()}"

    m_text = ""
    if isinstance(sp.components.m, str) and sp.components.m not in ("", "false"):
        m_text = sp.components.m

    slot_dict = {
        "name": _escape_latex(sp.name),
        "time": _escape_latex(sp.display_time()),
        "range": _escape_latex(sp.display_range()),
        "components": _escape_latex(sp.components.display()),
        "duration": _escape_latex(
            sp.duration[0].display() if sp.duration else "Special"
        ),
        "material": _escape_latex(m_text) if m_text else "",
        "entries": _clean_entries(sp.entries),
        "footer": _escape_latex(sp.school_display()),
        "level": "Cantrip" if sp.level == 0 else _escape_latex(f"Level {sp.level}"),
    }

    # Pre-render card interior for multi-page layout
    card_type = CardType.SPELL_WITH_MATERIAL if m_text else CardType.SPELL
    interior_tpl = _jinja_env.get_template(_INTERIOR_TEMPLATES[(size, card_type)])
    slot_dict["_content"] = interior_tpl.render(slot_dict)

    return _SlotProxy(slot_dict)


def render_document(
    all_slots: List[_SlotProxy],
    size: CardSize,
    card_type: CardType = CardType.SPELL,
) -> str:
    """Render a complete multi-page LaTeX document from pre-built card slots.

    Slots are chunked into pages (8 per page for MTG, 4 for 3×5).
    The last page is padded with blank slots as needed.

    Args:
        all_slots: List of slot proxies (one per card slot on a page).
        size: Card size (MTG or 3×5).
        card_type: Card type for template selection (e.g. FEAT).

    Returns:
        Complete multi-page LaTeX document as a string.
    """
    if card_type == CardType.FEAT:
        template_name = (
            _FEAT_PAGE_TEMPLATE_MTG if size == CardSize.MTG else _FEAT_PAGE_TEMPLATE_3X5
        )
    elif card_type == CardType.FEATURE:
        template_name = (
            _FEATURE_PAGE_TEMPLATE_MTG
            if size == CardSize.MTG
            else _FEATURE_PAGE_TEMPLATE_3X5
        )
    elif card_type == CardType.RACIAL_FEATURE:
        template_name = (
            _RACIAL_FEATURE_PAGE_TEMPLATE_MTG
            if size == CardSize.MTG
            else _RACIAL_FEATURE_PAGE_TEMPLATE_3X5
        )
    else:
        template_name = get_page_template_path(size)
    capacity = 8 if size == CardSize.MTG else 4

    # Build list of pages; each page is a list of _SlotProxy (length <= capacity)
    pages: list = []
    for i in range(0, len(all_slots), capacity):
        chunk = all_slots[i : i + capacity]
        pages.append(chunk)

    return _jinja_env.get_template(template_name).render(pages=pages)


def render_feat_card(
    feat: Feat,
    size: CardSize,
) -> str:
    """Render a single feat card LaTeX document.

    Args:
        feat: The feat model to render.
        size: Card size (MTG or 3×5).

    Returns:
        Complete LaTeX document as a string.
    """
    template_name = _FEAT_UNIFIED_TEMPLATE.get(
        size, _FEAT_UNIFIED_TEMPLATE[CardSize.MTG]
    )

    cleaned_entries = _clean_entries(_flatten_feat_entries(feat.entries))
    prereq = _format_prerequisite(feat.prerequisite) if feat.prerequisite else ""
    ability = _format_ability(feat.ability) if feat.ability else ""

    source_name = _SOURCE_NAMES.get(feat.source, feat.source)
    return _jinja_env.get_template(template_name).render(
        feat=feat,
        font_path=os.path.expanduser("/usr/share/fonts/opentype/opendyslexic"),
        name=_escape_latex(feat.name),
        prerequisite=_escape_latex(prereq) if prereq else "",
        ability=_escape_latex(ability) if ability else "",
        entries=cleaned_entries,
        source=_escape_latex(source_name),
    )


def _feat_to_slot(feat: Feat, size: CardSize = CardSize.MTG) -> _SlotProxy:
    """Convert a Feat model to a template slot dict with pre-rendered card interior."""
    prereq = _format_prerequisite(feat.prerequisite) if feat.prerequisite else ""
    ability = _format_ability(feat.ability) if feat.ability else ""
    source_name = _SOURCE_NAMES.get(feat.source, feat.source)

    slot_dict = {
        "name": _escape_latex(feat.name),
        "prerequisite": _escape_latex(prereq) if prereq else "",
        "ability": _escape_latex(ability) if ability else "",
        "entries": _clean_entries(_flatten_feat_entries(feat.entries)),
        "source": _escape_latex(source_name),
    }

    interior_tpl = _jinja_env.get_template(_INTERIOR_TEMPLATES[(size, CardType.FEAT)])
    slot_dict["_content"] = interior_tpl.render(slot_dict)

    return _SlotProxy(slot_dict)


def _find_split_point(text: str, max_chars: int) -> int:
    """Find a clean split point near where effective char count exceeds max_chars.

    Uses glyph advance widths so wide characters trigger splitting earlier.
    Prefers paragraph boundaries (double-space from _clean_entries),
    then sentence boundaries, then word boundaries.
    Returns the index in the escaped text to split at.
    """
    plain = _un_escape_latex(text)
    glyphs = _get_glyph_advances()
    avg = _font_avg_advance()

    # Find where the effective char count exceeds the threshold
    total = 0.0
    split_plain = len(plain)
    for i, ch in enumerate(plain):
        total += glyphs.get(ch, 0.5)
        if total / avg > max_chars:
            split_plain = i
            break

    if split_plain >= len(plain):
        return len(text)

    # Map plain text split position to escaped text
    escaped_pos = _map_plain_to_escaped(text, split_plain)

    threshold = int(escaped_pos * 0.7)

    # Paragraph boundary (double space separator from _clean_entries)
    para = text.rfind("  ", 0, escaped_pos)
    if para > threshold:
        return para

    # Sentence boundary
    sent = text.rfind(". ", 0, escaped_pos)
    if sent > threshold:
        return sent + 1

    # Word boundary
    word = text.rfind(" ", 0, escaped_pos)
    if word > threshold:
        return word

    # Hard split
    return escaped_pos


def _split_slot_raw(raw: dict, entries: str, max_chars: int) -> list[dict]:
    """Recursively split a raw slot dict by effective entry width.

    Uses glyph-advance-aware measurement instead of raw character count.
    Returns a list of dicts, each with entries truncated to fit max_chars.
    The first entry gets a \"[...]\" suffix, continuations get a \"[...] \" prefix.
    """
    if _effective_char_count(entries) <= max_chars:
        slot = dict(raw)
        slot["entries"] = entries
        return [slot]

    split = _find_split_point(entries, max_chars)
    first_half = entries[:split]
    second_half = entries[split:].lstrip()

    first = dict(raw)
    first["entries"] = first_half + " [...]"

    rest = _split_slot_raw(raw, second_half, max_chars)
    for r in rest:
        r["entries"] = "[...]  " + r["entries"]

    return [first] + rest


def _slots_for_spell(
    sp: Spell, max_entries_chars: int, size: CardSize = CardSize.MTG
) -> list[_SlotProxy]:
    """Convert a Spell model to one or more template slots.

    Long spells are split into multiple slots so entries fit on a single card.
    Each split slot gets a card number appended to the name, e.g. \"[1/3]\".
    """
    base = _spell_to_slot(sp, size)
    entries = base._d["entries"]

    if _effective_char_count(entries) <= max_entries_chars:
        return [base]

    raws = _split_slot_raw(base._d, entries, max_entries_chars)
    total = len(raws)

    # Re-render _content for each split slot (name and entries changed)
    card_type = (
        CardType.SPELL_WITH_MATERIAL if base._d.get("material", "") else CardType.SPELL
    )
    interior_tpl = _jinja_env.get_template(_INTERIOR_TEMPLATES[(size, card_type)])
    for i, raw in enumerate(raws, start=1):
        raw["name"] = raw["name"] + f" [{i}/{total}]"
        raw["_content"] = interior_tpl.render(raw)

    return [_SlotProxy(r) for r in raws]


def _slots_for_feat(
    feat: Feat, max_entries_chars: int, size: CardSize = CardSize.MTG
) -> list[_SlotProxy]:
    """Convert a Feat model to one or more template slots.

    Long feats are split into multiple slots so entries fit on a single card.
    Each split slot gets a card number appended to the name, e.g. \"[1/3]\".
    """
    base = _feat_to_slot(feat, size)
    entries = base._d["entries"]

    if _effective_char_count(entries) <= max_entries_chars:
        return [base]

    raws = _split_slot_raw(base._d, entries, max_entries_chars)
    total = len(raws)

    interior_tpl = _jinja_env.get_template(_INTERIOR_TEMPLATES[(size, CardType.FEAT)])
    for i, raw in enumerate(raws, start=1):
        raw["name"] = raw["name"] + f" [{i}/{total}]"
        raw["_content"] = interior_tpl.render(raw)

    return [_SlotProxy(r) for r in raws]


# ── Feature rendering ─────────────────────────────────────────────────────────


def render_feature_card(
    feature: ClassFeature,
    size: CardSize,
) -> str:
    """Render a single class feature card LaTeX document.

    Args:
        feature: The class feature model to render.
        size: Card size (MTG or 3x5).

    Returns:
        Complete LaTeX document as a string.
    """
    template_name = _FEAT_UNIFIED_TEMPLATE.get(
        size, _FEAT_UNIFIED_TEMPLATE[CardSize.MTG]
    )

    cleaned_entries = _clean_entries(_flatten_feat_entries(feature.entries))
    class_line = _format_class_line(feature)
    source_name = _SOURCE_NAMES.get(feature.source, feature.source)

    return _jinja_env.get_template(template_name).render(
        feature=feature,
        font_path=os.path.expanduser("/usr/share/fonts/opentype/opendyslexic"),
        name=_escape_latex(feature.name),
        class_line=_escape_latex(class_line),
        entries=cleaned_entries,
        source=_escape_latex(source_name),
    )


def _feature_to_slot(
    feature: ClassFeature, size: CardSize = CardSize.MTG
) -> _SlotProxy:
    """Convert a ClassFeature model to a template slot dict with pre-rendered card interior."""
    source_name = _SOURCE_NAMES.get(feature.source, feature.source)
    class_line = _format_class_line(feature)

    slot_dict = {
        "name": _escape_latex(feature.name),
        "class_line": _escape_latex(class_line),
        "entries": _clean_entries(_flatten_feat_entries(feature.entries)),
        "source": _escape_latex(source_name),
    }

    interior_tpl = _jinja_env.get_template(
        _INTERIOR_TEMPLATES[(size, CardType.FEATURE)]
    )
    slot_dict["_content"] = interior_tpl.render(slot_dict)

    return _SlotProxy(slot_dict)


def _slots_for_feature(
    feature: ClassFeature,
    max_entries_chars: int,
    size: CardSize = CardSize.MTG,
) -> list[_SlotProxy]:
    """Convert a ClassFeature model to one or more template slots.

    Long features are split into multiple slots so entries fit on a single card.
    Each split slot gets a card number appended to the name, e.g. \"[1/3]\".
    """
    base = _feature_to_slot(feature, size)
    entries = base._d["entries"]

    if _effective_char_count(entries) <= max_entries_chars:
        return [base]

    raws = _split_slot_raw(base._d, entries, max_entries_chars)
    total = len(raws)

    interior_tpl = _jinja_env.get_template(
        _INTERIOR_TEMPLATES[(size, CardType.FEATURE)]
    )
    for i, raw in enumerate(raws, start=1):
        raw["name"] = raw["name"] + f" [{i}/{total}]"
        raw["_content"] = interior_tpl.render(raw)

    return [_SlotProxy(r) for r in raws]


# ── Racial feature rendering ─────────────────────────────────────────────────


def _racial_feature_to_slot(
    feature: RacialFeature, size: CardSize = CardSize.MTG
) -> _SlotProxy:
    """Convert a RacialFeature model to a template slot dict with pre-rendered card interior."""
    source_name = _SOURCE_NAMES.get(feature.source, feature.source)
    race_line = _format_race_line(feature)

    slot_dict = {
        "name": _escape_latex(feature.name),
        "race_line": _escape_latex(race_line),
        "entries": _clean_entries(_flatten_feat_entries(feature.entries)),
        "source": _escape_latex(source_name),
    }

    interior_tpl = _jinja_env.get_template(
        _INTERIOR_TEMPLATES[(size, CardType.RACIAL_FEATURE)]
    )
    slot_dict["_content"] = interior_tpl.render(slot_dict)

    return _SlotProxy(slot_dict)


def _slots_for_racial_feature(
    feature: RacialFeature,
    max_entries_chars: int,
    size: CardSize = CardSize.MTG,
) -> list[_SlotProxy]:
    """Convert a RacialFeature model to one or more template slots.

    Long features are split into multiple slots so entries fit on a single card.
    Each split slot gets a card number appended to the name, e.g. \"[1/3]\".
    """
    base = _racial_feature_to_slot(feature, size)
    entries = base._d["entries"]

    if _effective_char_count(entries) <= max_entries_chars:
        return [base]

    raws = _split_slot_raw(base._d, entries, max_entries_chars)
    total = len(raws)

    interior_tpl = _jinja_env.get_template(
        _INTERIOR_TEMPLATES[(size, CardType.RACIAL_FEATURE)]
    )
    for i, raw in enumerate(raws, start=1):
        raw["name"] = raw["name"] + f" [{i}/{total}]"
        raw["_content"] = interior_tpl.render(raw)

    return [_SlotProxy(r) for r in raws]


# Keep render_page as a compatibility shim (renders a single page as a full doc)
def render_page(
    spells: List[Spell],
    size: CardSize,
    grouping: str = "",
) -> str:
    """Render a single-page LaTeX document (compatibility shim)."""
    slots = [_spell_to_slot(sp) for sp in spells]
    return render_document(slots, size)
