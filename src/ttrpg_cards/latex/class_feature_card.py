"""Class feature card interior builder and single-card document."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from pylatex import Command, HFill, NoEscape, VerticalSpace, Center, MiniPage, Itemize
from pylatex.base_classes import Container
from pylatex.position import HorizontalSpace
from pylatex.utils import bold

from .card_base import CardInteriorBuilder, CardSlot
from ..models import TextEntry, ListEntry, CardSize, CardType

if TYPE_CHECKING:
    from pylatex.document import Document


class ClassFeatureInteriorBuilder(CardInteriorBuilder):
    """Builds the interior of a class feature card."""

    def build(self, container: Container) -> None:
        with container.create(
            MiniPage(
                pos="t",
                height=r"\cardinnerh",
                width=NoEscape(r"\linewidth"),
                content_pos="t",
            )
        ) as mp:
            self._add_title(mp)
            self._add_class_line(mp)
            self._add_entries(mp)
            self._add_footer(mp)

    def _add_title(self, mp: Container) -> None:
        with mp.create(Center()):
            mp.append(Command("small"))
            mp.append(NoEscape(r"{\color{metatext}\textbf{" + self.slot.name + r"}}"))

    def _add_class_line(self, mp: Container) -> None:
        """Add horizontal rule then optional class/level line."""
        mp.append(HorizontalSpace(r"-\tcbinnerleft"))
        mp.append(
            NoEscape(
                r"{\color{cardborder}\rule{\dimexpr\linewidth+2\tcbinnerleft\relax}{1pt}}"
            )
        )
        mp.append(Command("par"))
        mp.append(Command("nobreak"))
        mp.append(Command("nointerlineskip"))
        mp.append(VerticalSpace("1mm"))

        if self.slot.class_line:
            mp.append(
                NoEscape(
                    r"{\color{cardtext}\tiny\textbf{" + self.slot.class_line + r"}}"
                )
            )
            mp.append(Command("par"))
            mp.append(Command("nobreak"))
            mp.append(Command("nointerlineskip"))
            mp.append(VerticalSpace("1mm"))
            mp.append(HorizontalSpace(r"-\tcbinnerleft"))
            mp.append(
                NoEscape(
                    r"{\color{cardborder}\rule{\dimexpr\linewidth+2\tcbinnerleft\relax}{1pt}}"
                )
            )
            mp.append(Command("par"))
            mp.append(Command("nobreak"))
            mp.append(Command("nointerlineskip"))
            mp.append(VerticalSpace("1mm"))

    def _add_entries(self, mp: Container) -> None:
        for entry in self.slot.entries:
            if isinstance(entry, TextEntry):
                mp.append(
                    NoEscape(r"{\color{cardtext}\cardtextsize " + entry.text + r"}")
                )
                mp.append(Command("par"))
            elif isinstance(entry, ListEntry):
                with mp.create(Itemize(options="nosep")) as it:
                    for item in entry.items:
                        it.add_item(
                            NoEscape(r"{\color{cardtext}\cardtextsize " + item + r"}")
                        )
        mp.append(HFill())

    def _add_footer(self, mp: Container) -> None:
        self._add_rule(mp)
        mp.append(VerticalSpace("0.5mm"))
        mp.append(
            NoEscape(
                r"{\color{cardtext}\cardtextsize "
                + bold(NoEscape(self.slot.footer))
                + r"}"
            )
        )
        mp.append(VerticalSpace("0.5mm"))


class ClassFeatureSingleCard:
    """Full single-card document for a class feature."""

    def __init__(self, feature, size: CardSize):
        self.doc = self._build_document(feature, size)

    def _build_document(self, feature, size: CardSize) -> Document:
        from pylatex import Document
        from .preamble import add_feature_preamble

        doc = Document(
            documentclass="article",
            geometry_options={
                "margin": "0mm",
                "paperwidth": "279.4mm" if size == CardSize.MTG else "215.9mm",
                "paperheight": "215.9mm" if size == CardSize.MTG else "279.4mm",
            },
            fontenc=cast(str, cast(object, None)),
            inputenc=cast(str, cast(object, None)),
            lmodern=False,
            textcomp=False,
            page_numbers=False,
            indent=False,
        )
        add_feature_preamble(doc, size)
        card_slot = self._slot_from_feature(feature, size)
        ClassFeatureInteriorBuilder(card_slot).build(doc)
        doc.change_document_style("empty")
        return doc

    def _slot_from_feature(self, feature, size: CardSize) -> CardSlot:
        subclass = (
            f" ({feature.subclassName})"
            if getattr(feature, "subclassName", None)
            else ""
        )
        class_line = f"{feature.className}{subclass} Level {feature.level}"

        return CardSlot(
            name=feature.name,
            entries=feature.entries,
            footer=feature.source,
            class_line=class_line,
            source=feature.source,
            size=size,
            card_type=CardType.FEATURE,
        )

    def write_tex(self, path: str) -> None:
        self.doc.generate_tex(path)

    def write_pdf(self, path: str) -> None:
        self.doc.generate_pdf(
            path,
            compiler="xelatex",
            clean_tex=False,
            clean=False,
            compiler_args=["-interaction=nonstopmode"],
        )
