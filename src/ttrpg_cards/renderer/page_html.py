from __future__ import annotations

from yattag import Doc

from ..models import CardSize, CardSlot, CardType
from .card_html import render_card
from .styles import card_base_css, colors, dims, font_css, grid_positions, page_css


def _blank_card_html(size: CardSize, pos_style: str) -> str:
    d = dims(size)
    cw, ch = d["card_w"], d["card_h"]
    arc = d["arc"]
    bg = colors(CardType.SPELL)["bg"]
    return (
        f'<div class="card" '
        f'style="width:{cw}mm;height:{ch}mm;border:none;'
        f'border-radius:{arc}mm;background:{bg};{pos_style}">'
        f"</div>"
    )


def render_document(
    slots: list[CardSlot],
    size: CardSize,
    _card_type: CardType = CardType.SPELL,
) -> str:
    """Return a complete HTML document string with @page rules and card grid."""
    d = dims(size)
    cols = int(d["cols"])
    rows = int(d["rows"])
    per_page = cols * rows
    gap = d["gap"]
    card_w = d["card_w"]
    card_h = d["card_h"]

    grid_w = cols * card_w + (cols - 1) * gap
    grid_h = rows * card_h + (rows - 1) * gap
    offset_x = (d["page_w"] - grid_w) / 2
    offset_y = (d["page_h"] - grid_h) / 2

    pages = [slots[i : i + per_page] for i in range(0, len(slots), per_page)]
    positions = grid_positions(size)

    doc, tag, text = Doc().tagtext()
    doc.asis("<!DOCTYPE html>")
    with tag("html"):
        with tag("head"):
            with tag("meta", charset="utf-8"):
                pass
            with tag("style"):
                text(font_css())
                text(page_css(size))
                text(card_base_css())
        with tag("body"):
            for page_slots in pages:
                with tag("div", klass="page"):
                    for idx, slot in enumerate(page_slots):
                        col, row = positions[idx]
                        left = offset_x + col * (card_w + gap)
                        top = offset_y + row * (card_h + gap)
                        pos = f"left:{left}mm;top:{top}mm;"
                        html = render_card(slot, pos_style=pos)
                        doc.asis(html)

                    # Fill empty grid positions with blank cards
                    for idx in range(len(page_slots), per_page):
                        col, row = positions[idx]
                        left = offset_x + col * (card_w + gap)
                        top = offset_y + row * (card_h + gap)
                        pos = f"left:{left}mm;top:{top}mm;"
                        doc.asis(_blank_card_html(size, pos))

    return doc.getvalue()
