"""Card layout arithmetic for adaptive font sizing and height-based overflow.

All dimensions are in points (1 pt = 1/72.27 inch = 0.3528 mm).
"""

from __future__ import annotations

import math

from ..models import CardSize, CardType
from ..text import effective_char_count

# ── Unit conversion ───────────────────────────────────────────────────────────

MM_TO_PT = 2.8346  # 1 mm = 2.8346 pt


def mm(x: float) -> float:
    """Convert millimetres to points."""
    return x * MM_TO_PT


# ── Card physical dimensions (pt) ─────────────────────────────────────────────

# Outer card dimensions
_CARD_W: dict[CardSize, float] = {
    CardSize.MTG: mm(63.5),
    CardSize.THREE_BY_FIVE: mm(76.2),
}
_CARD_H: dict[CardSize, float] = {
    CardSize.MTG: mm(88.9),
    CardSize.THREE_BY_FIVE: mm(127.0),
}

# tcolorbox frame: boxrule + inner padding (left+right, top+bottom)
# config.py uses: \dimexpr\cardh - 2mm - 3pt\relax   (MTG:   top=1.5mm + bottom=0.5mm + 2×1.5pt)
#                 \dimexpr\cardh - 2.5mm - 4pt\relax  (3x5:   top=2mm   + bottom=0.5mm + 2×2pt)
_INNER_H_SUBTRACT: dict[CardSize, float] = {
    CardSize.MTG: mm(2.0) + 3.0,  # 2mm + 3pt
    CardSize.THREE_BY_FIVE: mm(2.5) + 4.0,  # 2.5mm + 4pt
}

# Usable text width inside the tcolorbox (card width minus left+right padding)
_PAD_LR: dict[CardSize, float] = {
    CardSize.MTG: mm(1.5) * 2,
    CardSize.THREE_BY_FIVE: mm(2.0) * 2,
}
_BOXRULE: dict[CardSize, float] = {
    CardSize.MTG: 1.5,
    CardSize.THREE_BY_FIVE: 2.0,
}


def card_inner_height(size: CardSize) -> float:
    """Available interior height in pt (matches \\cardinnerh LaTeX length)."""
    return _CARD_H[size] - _INNER_H_SUBTRACT[size]


def card_text_width(size: CardSize) -> float:
    """Usable text width in pt inside the tcolorbox."""
    return _CARD_W[size] - _PAD_LR[size] - 2 * _BOXRULE[size]


# ── Fixed section heights (pt) ────────────────────────────────────────────────
# Measured from compiled output at the relevant font sizes.
#
# Title: \small (8.5pt/10.2pt baselineskip) in Center{} with \topsep=0pt = ~12pt
_TITLE_HEIGHT_PT = 12.0
#
# Stat table: tabularx with 2 data rows + 3 hlines.
# Each cell stacks \statlabel (5pt/6pt bls) + \statvalue (7pt/8pt bls) via \\.
# Row height ≈ 6+8+6pt padding = ~20pt per row; 2 rows + 3×1pt hlines + 0.2mm gap
# = 40 + 3 + 0.57 ≈ 44pt
_STAT_TABLE_HEIGHT_PT = 44.0
#
# Material: 7.5pt bls line + \par\nobreak\nointerlineskip + 0.5mm + 1pt rule + 0.5mm
# = 7.5 + 0 + 1.42 + 1 + 1.42 ≈ 12pt
_MATERIAL_HEIGHT_PT = 12.0
#
# Footer: 1pt rule + 0.5mm (1.42pt) + 7.5pt fixed text baselineskip ≈ 10pt
_FOOTER_HEIGHT_PT = 10.0
#
_FEAT_HEADER_LINE_PT = 10.0  # one prereq or ability line (tiny text + spacing)
_FEAT_SECTION_RULE_PT = 3.0  # rule + par/nobreak/nointerlineskip/1mm


# ── Available height for entries ──────────────────────────────────────────────


def available_entries_height(
    size: CardSize,
    card_type: CardType,
    has_material: bool = False,
    has_prereq: bool = False,
    has_ability: bool = False,
) -> float:
    """Return available height in points for the entries section.

    Subtracts fixed-height sections from the card interior height, then
    applies a 10% safety margin to account for \\par inter-paragraph spacing,
    list environment overhead, and measurement uncertainty.
    """
    h = card_inner_height(size)
    h -= _TITLE_HEIGHT_PT

    if card_type in (CardType.SPELL, CardType.SPELL_WITH_MATERIAL):
        h -= _STAT_TABLE_HEIGHT_PT
        if has_material:
            h -= _MATERIAL_HEIGHT_PT
    else:
        # Feat / feature / racial feature header section
        n_header_lines = (1 if has_prereq else 0) + (1 if has_ability else 0)
        if n_header_lines:
            h -= _FEAT_SECTION_RULE_PT  # opening rule (title→header)
            h -= n_header_lines * _FEAT_HEADER_LINE_PT
            if has_prereq and has_ability:
                h -= _FEAT_SECTION_RULE_PT  # separator between prereq and ability
            h -= _FEAT_SECTION_RULE_PT  # closing rule (header→entries)

    h -= _FOOTER_HEIGHT_PT
    # 10% safety margin: accounts for \par inter-paragraph spacing,
    # list environment overhead, and fixed-section measurement uncertainty.
    h *= 0.90
    return max(h, 0.0)


# ── Font candidates (C2) ──────────────────────────────────────────────────────

# (font_pt, baselineskip_pt) — largest first so we pick the biggest that fits
_FONT_CANDIDATES: list[tuple[float, float]] = [
    (8.0, 9.0),
    (7.5, 8.5),
    (7.0, 8.0),
    (6.5, 7.5),
    (6.0, 7.0),
    (5.5, 6.5),
    (5.0, 6.0),
]

# OpenDyslexic average glyph advance in em units (measured from font metrics).
# Actual mean across all glyphs in OpenDyslexic-Regular.otf = 0.6350.
# Must match _font_avg_advance() in text.py — effective_char_count() normalises
# by that constant, so estimate_lines() must use the same value.
_AVG_GLYPH_EM = 0.6350


def estimate_lines(
    entries_text: str,
    font_pt: float,
    line_pt: float,
    text_width_pt: float,
    n_paragraphs: int = 1,
) -> float:
    """Estimate number of lines entries will occupy at the given font size.

    Each paragraph boundary (\\par) forces the current line to end and starts
    a new one, effectively adding one extra line per paragraph break.
    """
    glyph_width_pt = font_pt * _AVG_GLYPH_EM
    chars_per_line = text_width_pt / glyph_width_pt
    eff_chars = effective_char_count(entries_text)
    if chars_per_line <= 0:
        return eff_chars
    text_lines = math.ceil(eff_chars / chars_per_line)
    # Each paragraph break forces a new line (last line of paragraph is short)
    par_breaks = max(0, n_paragraphs - 1)
    return text_lines + par_breaks


def pick_font_size(
    entries_text: str,
    size: CardSize,
    card_type: CardType,
    has_material: bool = False,
    has_prereq: bool = False,
    has_ability: bool = False,
    n_paragraphs: int = 1,
) -> tuple[float, float]:
    """Return (font_pt, baselineskip_pt) — the largest size where entries fit.

    Falls back to the smallest candidate if nothing fits (caller should
    then consider splitting the card).
    """
    text_w = card_text_width(size)

    for font_pt, line_pt in _FONT_CANDIDATES:
        avail_h = available_entries_height(
            size, card_type, has_material, has_prereq, has_ability
        )
        lines = estimate_lines(entries_text, font_pt, line_pt, text_w, n_paragraphs)
        if lines * line_pt <= avail_h:
            return font_pt, line_pt

    # Nothing fits — return smallest candidate; caller will split
    return _FONT_CANDIDATES[-1]


def entries_fit(
    entries_text: str,
    size: CardSize,
    card_type: CardType,
    has_material: bool = False,
    has_prereq: bool = False,
    has_ability: bool = False,
    n_paragraphs: int = 1,
) -> bool:
    """Return True if entries fit on one card at the smallest font size."""
    font_pt, line_pt = _FONT_CANDIDATES[-1]
    avail_h = available_entries_height(
        size, card_type, has_material, has_prereq, has_ability
    )
    text_w = card_text_width(size)
    lines = estimate_lines(entries_text, font_pt, line_pt, text_w, n_paragraphs)
    return lines * line_pt <= avail_h
