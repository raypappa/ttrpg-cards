"""Multi-card page layout using textpos grid."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from pylatex import Document, NoEscape
from pylatex.position import TextBlock

from ..models import CardSize, CardType
from .card_base import CardInteriorBuilder, CardSlot
from .commands import TColorBox
from .preamble import (
    add_preamble,
)
from .spell_card import SpellInteriorBuilder
from .feat_card import FeatInteriorBuilder
from .class_feature_card import ClassFeatureInteriorBuilder
from .racial_feature_card import RacialFeatureInteriorBuilder

if TYPE_CHECKING:
    pass

# Cards per page for each card size
CARDS_PER_PAGE: dict[CardSize, int] = {
    CardSize.MTG: 8,
    CardSize.THREE_BY_FIVE: 4,
}

# (col, row) grid positions for each card size
GRID_POSITIONS: dict[CardSize, list[tuple[int, int]]] = {
    CardSize.MTG: [
        (0, 0),
        (1, 0),
        (2, 0),
        (3, 0),
        (0, 1),
        (1, 1),
        (2, 1),
        (3, 1),
    ],
    CardSize.THREE_BY_FIVE: [(0, 0), (1, 0), (0, 1), (1, 1)],
}

# Map card_type → builder class
_BUILDER_MAP: dict[CardType, type[CardInteriorBuilder]] = {
    CardType.SPELL: SpellInteriorBuilder,
    CardType.SPELL_WITH_MATERIAL: SpellInteriorBuilder,
    CardType.FEAT: FeatInteriorBuilder,
    CardType.FEATURE: ClassFeatureInteriorBuilder,
    CardType.RACIAL_FEATURE: RacialFeatureInteriorBuilder,
}


def _tcolorbox_options(size: CardSize, blank: bool = False) -> NoEscape:
    """Return tcolorbox option string for a card (or blank placeholder)."""
    is_mtg = size == CardSize.MTG
    arc = "2mm" if is_mtg else "3mm"
    if blank:
        return NoEscape(
            r"width=\cardw,height=\cardh"
            f",colback=cardbg,colframe=cardbg,boxrule=0pt,arc={arc}"
        )
    left = right = top = bottom = "1.5mm" if is_mtg else "2mm"
    boxrule = "1.5pt" if is_mtg else "2pt"
    return NoEscape(
        r"width=\cardw,height=\cardh"
        f",colback=cardbg,colframe=cardborder,boxrule={boxrule},arc={arc}"
        f",boxsep=0mm,left={left},right={right},top={top},bottom={bottom}"
        ",valign=top,enhanced,clip upper=true"
    )


class MultiCardDocument:
    """Multi-page document with N cards per page via textpos grid."""

    def __init__(
        self,
        slots: list[CardSlot],
        size: CardSize,
        card_type: CardType = CardType.SPELL,
    ):
        self.size = size
        self.card_type = card_type
        self.doc = self._build_document(slots)

    @staticmethod
    def _create_base_document(size: CardSize, card_type: CardType) -> Document:
        """Build the document shell with geometry and preamble."""
        landscape = size == CardSize.MTG
        geo: dict[str, str] = {
            "paperwidth": "279.4mm" if landscape else "215.9mm",
            "paperheight": "215.9mm" if landscape else "279.4mm",
            "margin": "0mm",
        }
        doc = Document(
            documentclass="article",
            geometry_options=geo,
            fontenc=cast(str, cast(object, None)),
            inputenc=cast(str, cast(object, None)),
            lmodern=False,
            textcomp=False,
            page_numbers=False,
            indent=False,
        )
        add_preamble(doc, size, card_type)
        doc.change_document_style("empty")
        return doc

    def _build_document(self, slots: list[CardSlot]) -> Document:
        doc = self._create_base_document(self.size, self.card_type)
        per_page = CARDS_PER_PAGE[self.size]
        pages = [slots[i : i + per_page] for i in range(0, len(slots), per_page)]
        for i, page_slots in enumerate(pages):
            if i > 0:
                # \clearpage (not \newpage) forces a physical page boundary.
                # textpos "overlay" removes boxes from normal flow, so we also
                # need a zero-height strut to give LaTeX something to typeset
                # on each page — otherwise \clearpage collapses empty pages.
                doc.append(NoEscape(r"\clearpage\strut"))
            else:
                # First page also needs a strut so the page isn't empty.
                doc.append(NoEscape(r"\strut"))
            self._add_page(doc, page_slots)
        return doc

    def _add_page(self, doc: Document, page_slots: list[CardSlot]) -> None:
        positions = GRID_POSITIONS[self.size]
        builder_cls = _BUILDER_MAP.get(self.card_type, SpellInteriorBuilder)

        for (col, row), slot in zip(positions, page_slots):
            with doc.create(TextBlock(width=1, horizontal_pos=col, vertical_pos=row)):
                with doc.create(TColorBox(options=_tcolorbox_options(self.size))):
                    builder_cls(slot).build(doc)

        # Pad remaining grid positions with blank cards
        for col, row in positions[len(page_slots) :]:
            with doc.create(TextBlock(width=1, horizontal_pos=col, vertical_pos=row)):
                with doc.create(
                    TColorBox(options=_tcolorbox_options(self.size, blank=True))
                ):
                    pass

    def write_tex(self, path: str) -> None:
        # generate_tex() appends ".tex" automatically — strip it first to avoid
        # producing "foo.tex.tex".
        stem = path[:-4] if path.endswith(".tex") else path
        self.doc.generate_tex(stem)

    def write_pdf(self, path: str) -> None:
        self.doc.generate_pdf(
            path,
            compiler="xelatex",
            clean_tex=False,
            clean=False,
            compiler_args=["-interaction=nonstopmode"],
        )
