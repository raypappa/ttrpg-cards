from __future__ import annotations

import math

from ..models import CardSize, CardType
from .styles import dims

# (font_pt, baselineskip_pt) — largest first
FONT_CANDIDATES: list[tuple[float, float]] = [
    (8.5, 9.5),
    (8.0, 9.0),
    (7.5, 8.5),
    (7.0, 8.0),
    (6.5, 7.5),
    (6.0, 7.0),
]

# Approximate advance width for OpenDyslexicMono as fraction of font_pt
# Measured from rendered PDF: 80 'x' at 6pt span 351.36pt → 4.392pt per char → 0.732
_MONO_CHAR_RATIO = 0.73

# Estimated section heights in mm (based on actual measured PDF output)
_TITLE_MM = 5.5
_STAT_TABLE_MM = 13.0  # measured: ~12.6mm for 2-row stat table
_MATERIAL_LINE_MM = 3.7  # mm per line of material text (line-height ~10.5pt + hr share)
_MATERIAL_HR_MM = 0.35  # 1pt hr border
_FOOTER_MM = 4.0
_ENTRIES_PAD_MM = 0.2
_FEAT_HEADER_LINE_MM = 3.0
_FEAT_SECTION_RULE_MM = 1.5


def _material_height_mm(text: str) -> float:
    """Estimate rendered height of a material-component line."""
    if not text:
        return 0.0
    # At 6pt mono, ~39 chars/line on MTG; line-height ~10.5pt in weasyprint
    cpl = 39
    lines = max(1, math.ceil(len(text) / cpl))
    return lines * _MATERIAL_LINE_MM + _MATERIAL_HR_MM


def text_width_mm(size: CardSize) -> float:
    d = dims(size)
    boxrule_mm = d["boxrule"] / 72 * 25.4
    return d["card_w"] - 2 * d["pad_lr"] - 2 * boxrule_mm


def chars_per_line(size: CardSize, font_pt: float) -> int:
    tw = text_width_mm(size)
    char_width = font_pt * 0.3528 * _MONO_CHAR_RATIO
    return int(tw / char_width)


def available_entries_height(
    size: CardSize,
    card_type: CardType,
    has_material: bool = False,
    has_prereq: bool = False,
    has_ability: bool = False,
    material_text: str = "",
) -> float:
    d = dims(size)
    h = d["card_h"] - d["pad_top"] - d["pad_bot"]
    h -= _TITLE_MM

    if card_type in (CardType.SPELL, CardType.SPELL_WITH_MATERIAL):
        h -= _STAT_TABLE_MM
        if has_material:
            h -= _material_height_mm(material_text)
    else:
        n_header_lines = (1 if has_prereq else 0) + (1 if has_ability else 0)
        if n_header_lines:
            h -= _FEAT_SECTION_RULE_MM
            h -= n_header_lines * _FEAT_HEADER_LINE_MM
            if has_prereq and has_ability:
                h -= _FEAT_SECTION_RULE_MM
            h -= _FEAT_SECTION_RULE_MM

    h -= _FOOTER_MM
    h -= _ENTRIES_PAD_MM

    # 3% safety margin for measurement uncertainty
    h *= 0.97
    return max(h, 0.0)


def estimate_lines(
    entries_text: str,
    font_pt: float,
    line_pt: float,
    size: CardSize,
    n_paragraphs: int = 1,
    n_list_items: int = 0,
) -> float:
    cpl = chars_per_line(size, font_pt)
    text_lines = math.ceil(len(entries_text) / cpl * 1.25)
    # Paragraph gap: CSS margin-bottom 0.15em, last-child 0
    para_gap = (n_paragraphs - 1) * font_pt * 0.15 / line_pt
    # List item gap: CSS margin-bottom 0.1em, last-child 0
    li_gap = n_list_items * font_pt * 0.1 / line_pt
    return text_lines + para_gap + li_gap


def pick_font_size(
    entries_text: str,
    size: CardSize,
    card_type: CardType,
    has_material: bool = False,
    has_prereq: bool = False,
    has_ability: bool = False,
    n_paragraphs: int = 1,
    n_list_items: int = 0,
    material_text: str = "",
) -> tuple[float, float]:
    for font_pt, line_pt in FONT_CANDIDATES:
        avail_h = available_entries_height(
            size, card_type, has_material, has_prereq, has_ability, material_text
        )
        lines = estimate_lines(
            entries_text, font_pt, line_pt, size, n_paragraphs, n_list_items
        )
        if lines * line_pt / 72 * 25.4 <= avail_h:
            return font_pt, line_pt

    return FONT_CANDIDATES[-1]


def baselineskip_for(font_pt: float) -> float:
    """Return the matching baselineskip for a given font size.

    Looks up the closest ``(font_pt, baselineskip_pt)`` pair from
    ``FONT_CANDIDATES``.  Falls back to ``font_pt + 1.0`` when no exact
    match exists (e.g. user-specified sizes).
    """
    for fp, lp in FONT_CANDIDATES:
        if abs(fp - font_pt) < 0.01:
            return lp
    return font_pt + 1.0


def entries_fit(
    entries_text: str,
    size: CardSize,
    card_type: CardType,
    has_material: bool = False,
    has_prereq: bool = False,
    has_ability: bool = False,
    n_paragraphs: int = 1,
    n_list_items: int = 0,
    material_text: str = "",
) -> bool:
    font_pt, line_pt = FONT_CANDIDATES[-1]
    avail_h = available_entries_height(
        size, card_type, has_material, has_prereq, has_ability, material_text
    )
    lines = estimate_lines(
        entries_text, font_pt, line_pt, size, n_paragraphs, n_list_items
    )
    return lines * line_pt / 72 * 25.4 <= avail_h
