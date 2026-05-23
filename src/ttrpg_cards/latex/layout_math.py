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
# card_inner_h = cardh - top_pad - bottom_pad - 2*boxrule  (approx)
# config.py uses: \dimexpr\cardh - 3mm - 3pt\relax  (MTG)
#                 \dimexpr\cardh - 4mm - 4pt\relax  (3x5)
_INNER_H_SUBTRACT: dict[CardSize, float] = {
    CardSize.MTG: mm(3.0) + 3.0,  # 3mm + 3pt
    CardSize.THREE_BY_FIVE: mm(4.0) + 4.0,  # 4mm + 4pt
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
# Measured empirically from compiled output at the relevant font sizes.
# Title uses \small (≈8.5pt text) in Center{}; stat table uses two tabularx rows.

_TITLE_HEIGHT_PT = 13.0  # Center{} with \small text + implicit spacing
_STAT_TABLE_HEIGHT_PT = 28.0  # tabularx with 2 data rows + 3 hlines
_MATERIAL_HEIGHT_PT = 14.0  # italic line + rule + 0.5mm vspace each side
# Footer height = rule line (inline \rule occupies one baselineskip of surrounding
# adaptive font) + 0.5mm gap (1.42pt) + fixed 7.5pt footer-text baselineskip.
_FOOTER_FIXED_PT = mm(0.5) + 7.5  # 1.42 + 7.5 = ~8.92 pt (font-independent part)
_FEAT_HEADER_LINE_PT = 10.0  # one prereq or ability line (tiny text + spacing)
_FEAT_SECTION_RULE_PT = 3.0  # rule + par/nobreak/nointerlineskip/1mm


# ── Available height for entries ──────────────────────────────────────────────


def footer_height(baselineskip_pt: float) -> float:
    """Height consumed by the spell-card footer at the given adaptive baselineskip.

    The footer rule is an inline \\rule — it occupies one line of the surrounding
    adaptive font (= baselineskip_pt), then a 0.5mm gap, then one fixed 6pt/7.5pt
    text line.
    """
    return baselineskip_pt + _FOOTER_FIXED_PT


def available_entries_height(
    size: CardSize,
    card_type: CardType,
    baselineskip_pt: float,
    has_material: bool = False,
    has_prereq: bool = False,
    has_ability: bool = False,
) -> float:
    """Return available height in points for the entries section.

    Subtracts fixed-height sections from the card interior height.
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

    h -= footer_height(baselineskip_pt)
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

# OpenDyslexic average glyph advance in em units (measured from font metrics)
_AVG_GLYPH_EM = 0.5373


def estimate_lines(
    entries_text: str,
    font_pt: float,
    line_pt: float,
    text_width_pt: float,
) -> float:
    """Estimate number of lines entries will occupy at the given font size."""
    glyph_width_pt = font_pt * _AVG_GLYPH_EM
    chars_per_line = text_width_pt / glyph_width_pt
    eff_chars = effective_char_count(entries_text)
    if chars_per_line <= 0:
        return eff_chars
    return math.ceil(eff_chars / chars_per_line)


def pick_font_size(
    entries_text: str,
    size: CardSize,
    card_type: CardType,
    has_material: bool = False,
    has_prereq: bool = False,
    has_ability: bool = False,
) -> tuple[float, float]:
    """Return (font_pt, baselineskip_pt) — the largest size where entries fit.

    Falls back to the smallest candidate if nothing fits (caller should
    then consider splitting the card).
    """
    text_w = card_text_width(size)

    for font_pt, line_pt in _FONT_CANDIDATES:
        avail_h = available_entries_height(
            size, card_type, line_pt, has_material, has_prereq, has_ability
        )
        lines = estimate_lines(entries_text, font_pt, line_pt, text_w)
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
) -> bool:
    """Return True if entries fit on one card at the smallest font size."""
    font_pt, line_pt = _FONT_CANDIDATES[-1]
    avail_h = available_entries_height(
        size, card_type, line_pt, has_material, has_prereq, has_ability
    )
    text_w = card_text_width(size)
    lines = estimate_lines(entries_text, font_pt, line_pt, text_w)
    return lines * line_pt <= avail_h
