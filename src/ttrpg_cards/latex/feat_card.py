"""Feat card interior builder and single-card document."""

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


class FeatInteriorBuilder(CardInteriorBuilder):
    """Builds the interior of a feat card (inside tcolorbox/minipage)."""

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
            self._add_prereq_ability(mp)
            self._add_entries(mp)
            self._add_footer(mp)

    def _add_title(self, mp: Container) -> None:
        with mp.create(Center()):
            mp.append(Command("small"))
            mp.append(NoEscape(r"{\color{metatext}\textbf{" + self.slot.name + r"}}"))

    def _add_prereq_ability(self, mp: Container) -> None:
        """Add prerequisite and/or ability-score-increase lines."""
        has_prereq = bool(self.slot.prerequisite)
        has_ability = bool(self.slot.ability)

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

        if has_prereq:
            mp.append(
                NoEscape(
                    r"{\color{cardtext}\tiny\textbf{Prerequisites: }}"
                    r"{\color{metatext}\tiny\textit{" + self.slot.prerequisite + r"}}"
                )
            )
            mp.append(Command("par"))
            mp.append(Command("nobreak"))
            mp.append(Command("nointerlineskip"))
            mp.append(VerticalSpace("1mm"))

        if has_ability:
            if has_prereq:
                # separator rule between prereq and ability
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
            mp.append(
                NoEscape(
                    r"{\color{cardtext}\tiny\textbf{Ability Increase: }}"
                    r"{\color{metatext}\tiny " + self.slot.ability + r"}"
                )
            )
            mp.append(Command("par"))
            mp.append(Command("nobreak"))
            mp.append(Command("nointerlineskip"))
            mp.append(VerticalSpace("1mm"))

        if has_prereq or has_ability:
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


class FeatSingleCard:
    """Full single-card document for a feat (for test/standalone output)."""

    def __init__(self, feat, size: CardSize):
        self.doc = self._build_document(feat, size)

    def _build_document(self, feat, size: CardSize) -> Document:
        from pylatex import Document
        from .preamble import add_feat_preamble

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
        add_feat_preamble(doc, size)
        card_slot = self._slot_from_feat(feat, size)
        FeatInteriorBuilder(card_slot).build(doc)
        doc.change_document_style("empty")
        return doc

    def _slot_from_feat(self, feat, size: CardSize) -> CardSlot:
        from ..templates import _format_prerequisite, _format_ability

        prereq = _format_prerequisite(feat.prerequisite) if feat.prerequisite else ""
        ability = _format_ability(feat.ability) if feat.ability else ""

        return CardSlot(
            name=feat.name,
            entries=feat.entries,
            footer=feat.source,
            prerequisite=prereq,
            ability=ability,
            source=feat.source,
            size=size,
            card_type=CardType.FEAT,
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
