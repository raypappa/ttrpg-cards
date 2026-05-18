"""LaTeX template engine for rendering spell cards."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING, List, Optional

from jinja2 import Environment, FileSystemLoader

from ..models import CardSize, Spell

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


def _clean_entries(entries: List[str]) -> str:
    """Clean spell entries: strip 5etools markup, merge into LaTeX paragraph."""
    lines = []
    for entry in entries:
        import re

        cleaned = re.sub(r"\{[^}]*\}", "", entry)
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

# ── Template paths ───────────────────────────────────────────────────────────

# One template per size — casting time only affects the displayed text, not layout
UNIFIED_TEMPLATE: dict[CardSize, str] = {
    CardSize.MTG: "spells/spell_card_mtg.tex.jinja2",
    CardSize.THREE_BY_FIVE: "spells/spell_card_3x5.tex.jinja2",
}

# Page templates: all cards on one page
_PAGE_TEMPLATE_MTG = "pages/cards_8_mtg.tex.jinja2"
_PAGE_TEMPLATE_3X5 = "pages/cards_4_3x5.tex.jinja2"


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


def render_page(
    spells: List[Spell],
    size: CardSize,
    grouping: str = "",
) -> str:
    """Render a page of multiple spell cards (for printing).

    Always pads to full page capacity (8 for MTG, 4 for 3×5).
    Missing card slots render as blank cards.

    Args:
        spells: List of spell models to place on one page (may be fewer than page capacity).
        size: Card size (MTG or 3×5).
        grouping: Directory grouping string.

    Returns:
        Complete page LaTeX document as a string.
    """
    template_name = get_page_template_path(size)

    # Determine page capacity
    capacity = 8 if size == CardSize.MTG else 4

    def _level_bar(sp: Spell) -> str:
        """Build footer text: 'Cantrip Evocation' or '1st level Abjuration'."""
        if sp.level == 0:
            return sp.school_display()
        suffix = (
            "st"
            if sp.level == 1
            else "nd"
            if sp.level == 2
            else "rd"
            if sp.level == 3
            else "th"
        )
        return f"{sp.level}{suffix} level {sp.school_display()}"

    def _pad_slot(idx: int):
        if idx < len(spells):
            sp = spells[idx]
            m_text = ""
            if isinstance(sp.components.m, str) and sp.components.m not in (
                "",
                "false",
            ):
                m_text = sp.components.m
            return {
                "name": _escape_latex(sp.name),
                "time": _escape_latex(sp.display_time()),
                "range": _escape_latex(sp.display_range()),
                "components": _escape_latex(sp.components.display()),
                "duration": _escape_latex(
                    sp.duration[0].display() if sp.duration else "Special"
                ),
                "material": _escape_latex(m_text) if m_text else "",
                "entries": _clean_entries(sp.entries),
                "footer": _escape_latex(_level_bar(sp)),
            }
        else:
            return {
                "name": "",
                "time": "",
                "range": "",
                "components": "",
                "duration": "",
                "material": "",
                "entries": "",
                "footer": "",
            }

    # Build 8 or 4 slots
    context = {}
    for i in range(capacity):
        slot = _pad_slot(i)
        n = i + 1
        context[f"name{n}"] = slot["name"]
        context[f"time{n}"] = slot["time"]
        context[f"range{n}"] = slot["range"]
        context[f"components{n}"] = slot["components"]
        context[f"duration{n}"] = slot["duration"]
        context[f"material{n}"] = slot["material"]
        context[f"entries{n}"] = slot["entries"]
        context[f"footer{n}"] = slot["footer"]

    return _jinja_env.get_template(template_name).render(**context)
