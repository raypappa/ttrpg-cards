"""Spell card interior builder and single-card document."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from pylatex import (
    Command,
    HFill,
    NoEscape,
    VerticalSpace,
    Center,
    MiniPage,
    Tabularx,
    Itemize,
)
from pylatex.base_classes import Container
from pylatex.basic import TextColor
from pylatex.position import HorizontalSpace
from pylatex.utils import bold, italic
from .commands import RenewCommand

from .card_base import CardInteriorBuilder, CardSlot
from ..models import TextEntry, ListEntry, CardSize, CardType

if TYPE_CHECKING:
    from pylatex.document import Document


class SpellInteriorBuilder(CardInteriorBuilder):
    """Builds the interior of a spell card (inside tcolorbox/minipage)."""

    def build(self, container: Container) -> None:
        """Populate a document/container with interior elements."""
        with container.create(
            MiniPage(
                pos="t",
                height=r"\cardinnerh",
                width=NoEscape(r"\linewidth"),
                content_pos="t",
            )
        ) as mp:
            self._add_title(mp)
            self._add_stat_table(mp)
            self._add_material_component(mp)
            self._add_entries(mp)
            self._add_footer(mp)

    def _set_font_size(self, container: Container) -> None:
        """Override \\cardtextsize with this card's chosen font/metric."""
        container.append(
            RenewCommand(
                "\\cardtextsize",
                definition=(
                    rf"\fontsize{{{self.slot.font_pt}pt}}"
                    rf"{{{self.slot.baselineskip_pt}pt}}\selectfont"
                ),
            )
        )

    def _add_title(self, mp: Container) -> None:
        """Add the spell title centered at the top."""
        self._set_font_size(mp)
        with mp.create(Center()):
            mp.append(Command("small"))
            mp.append(bold(TextColor("cardtext", self.slot.name)))
        # No \vspace correction needed — \topsep/\partopsep are 0pt (Option C1)

    def _add_stat_table(self, mp: Container) -> None:
        """Add the spell statistics table (casting time, range, components, duration)."""
        mp.append(HorizontalSpace(r"-\tcbinnerleft"))
        width_arg = NoEscape(r"\dimexpr\linewidth+2\tcbinnerleft\relax")
        with mp.create(Tabularx("C|D", width_argument=width_arg)) as table:
            table.add_hline()
            table.add_row(
                NoEscape(r"\statlabel{Casting Time}\statvalue{" + self.slot.time + "}"),
                NoEscape(r"\statlabel{Range}\statvalue{" + self.slot.range + "}"),
            )
            table.add_hline()
            table.add_row(
                NoEscape(
                    r"\statlabel{Components}\statvalue{" + self.slot.components + "}"
                ),
                NoEscape(r"\statlabel{Duration}\statvalue{" + self.slot.duration + "}"),
            )
            table.add_hline()
        mp.append(VerticalSpace("0.2mm"))

    def _add_material_component(self, mp: Container) -> None:
        """Add the material component line if present."""
        if self.slot.material:
            mp.append(
                NoEscape(
                    r"{\color{cardtext}\cardtextsize "
                    + italic(NoEscape(self.slot.material))
                    + r"}"
                )
            )
            mp.append(VerticalSpace("0.5mm"))
            self._add_rule(mp)
            mp.append(VerticalSpace("0.5mm"))

    def _add_entries(self, mp: Container) -> None:
        """Add the spell description entries."""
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
                            NoEscape(
                                r"{\color{cardtext}\cardtextsize " + item + r"}",
                            )
                        )
        mp.append(HFill())

    def _add_rule(self, container: Container) -> None:
        """Add a horizontal rule."""
        container.append(HorizontalSpace(r"-\tcbinnerleft"))
        container.append(
            TextColor(
                "cardborder",
                Command(
                    "rule",
                    arguments=[
                        NoEscape(r"\dimexpr\linewidth+2\tcbinnerleft\relax"),
                        "1pt",
                    ],
                ),
            )
        )

    def _add_footer(self, mp: Container) -> None:
        """Add the footer with rule, level, and footer text."""
        self._add_rule(mp)
        mp.append(VerticalSpace("0.5mm"))
        mp.append(
            NoEscape(
                r"{\color{cardtext}\cardtextsize "
                + bold(NoEscape(self.slot.footer))
                + r"}"
            )
        )
        mp.append(HFill())
        mp.append(NoEscape(self.slot.level))
        mp.append(VerticalSpace("0.5mm"))


class SpellSingleCard:
    """Full single-card document (for test/standalone output)."""

    def __init__(self, spell, size):
        self.doc = self._build_document(spell, size)

    def _build_document(self, spell, size: CardSize) -> Document:
        from pylatex import Document
        from .preamble import add_spell_preamble

        doc = Document(
            documentclass="article",
            geometry_options={
                "margin": "0mm",
                "paperwidth": "279.4mm" if size == CardSize.MTG else "215.9mm",
                "paperheight": "215.9mm" if size == CardSize.MTG else "279.4mm",
            },
            fontenc=cast(
                str, cast(object, None)
            ),  # pylatex uses None to skip fontenc package
            inputenc=cast(
                str, cast(object, None)
            ),  # pylatex uses None to skip inputenc package
            lmodern=False,
            textcomp=False,
            page_numbers=False,
            indent=False,
        )
        add_spell_preamble(doc, size)
        card_slot = self._slot_from_spell(spell, size)
        SpellInteriorBuilder(card_slot).build(doc)
        doc.change_document_style("empty")
        return doc

    def _slot_from_spell(self, spell, size: CardSize) -> CardSlot:
        """Convert a Spell model to a CardSlot."""
        # Material component text
        m_text = ""
        if isinstance(spell.components.m, str) and spell.components.m not in (
            "",
            "false",
        ):
            m_text = spell.components.m

        return CardSlot(
            name=spell.name,
            time=spell.display_time(),
            range=spell.display_range(),
            components=spell.components.display(),
            duration=spell.duration[0].display() if spell.duration else "Special",
            material=m_text,
            entries=spell.entries,
            footer=spell.school_display(),
            level="Cantrip" if spell.level == 0 else f"Level {spell.level}",
            source=spell.source,
            size=size,
            card_type=(CardType.SPELL_WITH_MATERIAL if m_text else CardType.SPELL),
        )

    def write_tex(self, path: str) -> None:
        """Write the LaTeX source to a file."""
        self.doc.generate_tex(path)

    def write_pdf(self, path: str) -> None:
        """Compile to PDF."""
        self.doc.generate_pdf(
            path,
            compiler="xelatex",
            clean_tex=False,
            clean=False,
            compiler_args=["-interaction=nonstopmode"],
        )
