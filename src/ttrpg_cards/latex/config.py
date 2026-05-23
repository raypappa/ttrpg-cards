"""Card dimensions, colors, fonts and geometry constants."""

from __future__ import annotations

import os

from ..models import CardSize


FONT_DIR = os.path.expanduser("/usr/share/fonts/opentype/opendyslexic")


def card_dimensions(size: CardSize) -> tuple[str, str, str, str, str]:
    """Return (card_width, card_height, card_inner_height, gutter, tcb_inner_left)."""
    if size == CardSize.MTG:
        return ("63.5mm", "88.9mm", r"\dimexpr\cardh-2mm-3pt\relax", "2.646mm", "1.5mm")
    return ("76.2mm", "127mm", r"\dimexpr\cardh-2.5mm-4pt\relax", "2.646mm", "2mm")


CARD_FRAME_OPTIONS: dict[CardSize, dict[str, str]] = {
    CardSize.MTG: {
        "boxrule": "1.5pt",
        "arc": "2mm",
        "left": "1.5mm",
        "right": "1.5mm",
        "top": "1.5mm",
        "bottom": "0.5mm",
    },
    CardSize.THREE_BY_FIVE: {
        "boxrule": "2pt",
        "arc": "3mm",
        "left": "2mm",
        "right": "2mm",
        "top": "2mm",
        "bottom": "0.5mm",
    },
}


PAGE_GEOMETRY: dict[CardSize, dict[str, str]] = {
    CardSize.MTG: {
        "paperwidth": "279.4mm",
        "paperheight": "215.9mm",
    },
    CardSize.THREE_BY_FIVE: {
        "paperwidth": "215.9mm",
        "paperheight": "279.4mm",
    },
}
