"""Preamble builders that install packages, colors, dimensions and macros."""

from __future__ import annotations

from pylatex import Command, Document, NoEscape
from pylatex.package import Package
from pylatex.table import COLUMN_LETTERS

from ..models import CardSize, CardType
from .commands import NewLength, ProvideCommand, RenewCommand, SetLength
from .config import FONT_DIR, card_dimensions


def _common_packages(doc: Document) -> None:
    """Install packages shared by all card types."""
    doc.packages.add(Package("fontspec"))
    doc.packages.add(Package("xcolor"))
    doc.packages.add(Package("calc"))
    doc.packages.add(Package("array"))
    doc.packages.add(Package("textpos", options=["absolute", "overlay"]))
    doc.packages.add(Package("enumitem"))
    doc.preamble.append(NoEscape(r"\setlist[itemize]{nosep,leftmargin=*,labelsep=2pt}"))
    doc.preamble.append(NoEscape(r"\setlist[enumerate]{nosep}"))
    # Option C1: zero out \topsep and \partopsep so Center/list envs add no extra padding
    doc.preamble.append(SetLength("\\topsep", "0pt"))
    doc.preamble.append(SetLength("\\partopsep", "0pt"))
    # Allow looser line breaks to prevent overfull hboxes from character-width variance
    doc.preamble.append(SetLength("\\emergencystretch", "1em"))


def _setmainfont(doc: Document) -> None:
    """Install OpenDyslexic as the document font."""
    doc.preamble.append(
        Command(
            "setmainfont",
            options=[
                NoEscape("Path=" + FONT_DIR + "/"),
                NoEscape("Extension=.otf"),
                NoEscape("UprightFont=OpenDyslexic-Regular"),
                NoEscape("BoldFont=OpenDyslexic-Bold"),
                NoEscape("ItalicFont=OpenDyslexic-Italic"),
                NoEscape("BoldItalicFont=OpenDyslexic-BoldItalic"),
            ],
            arguments=NoEscape("OpenDyslexic-Regular"),
        )
    )


def _card_dimension_lengths(doc: Document, size: CardSize) -> None:
    """Install card width/height/frame length registers."""
    card_w, card_h, card_inner_h, gutter, tcb_inner = card_dimensions(size)
    doc.preamble.append(NewLength("\\cardw"))
    doc.preamble.append(SetLength("\\cardw", card_w))
    doc.preamble.append(NewLength("\\cardh"))
    doc.preamble.append(SetLength("\\cardh", card_h))
    doc.preamble.append(NewLength("\\cardinnerh"))
    doc.preamble.append(SetLength("\\cardinnerh", card_inner_h))
    doc.preamble.append(NewLength("\\tcbinnerleft"))
    doc.preamble.append(SetLength("\\tcbinnerleft", tcb_inner))
    doc.preamble.append(NewLength("\\cgap"))
    doc.preamble.append(SetLength("\\cgap", gutter))
    doc.preamble.append(SetLength("\\TPHorizModule", r"\cardw + \cgap"))
    doc.preamble.append(SetLength("\\TPVertModule", r"\cardh + \cgap"))
    doc.preamble.append(SetLength("\\parindent", "0pt"))


def add_spell_preamble(doc: Document, size: CardSize) -> None:
    """Install preamble for spell cards (red accent)."""
    _common_packages(doc)
    _setmainfont(doc)
    # tcolorbox + tabularx for spell stat tables
    doc.packages.add(Package("tcolorbox"))
    doc.packages.add(Package("tabularx"))
    doc.packages.add(Package("colortbl"))
    doc.preamble.append(Command("tcbuselibrary", "skins"))
    # Colors
    doc.add_color("cardbg", "HTML", "F2EBD9")
    doc.add_color("cardborder", "HTML", "C03E2E")
    doc.add_color("metatext", "HTML", "C03E2E")
    doc.add_color("cardtext", "HTML", "000000")
    # Dimensions
    _card_dimension_lengths(doc, size)
    # Card text size
    doc.preamble.append(
        ProvideCommand(
            "\\cardtextsize",
            definition=r"\fontsize{6pt}{7.5pt}\selectfont",
        )
    )
    # Stat label / value commands
    doc.preamble.append(
        ProvideCommand(
            "\\statlabel",
            nargs=1,
            definition=(
                r"{\color{metatext}\textbf{\fontsize{7pt}{8.5pt}\selectfont #1}}"
                r"\par\vspace{-1.5mm}"
            ),
        )
    )
    doc.preamble.append(
        ProvideCommand(
            "\\statvalue",
            nargs=1,
            definition=r"{\color{cardtext}\cardtextsize #1}",
        )
    )
    # Table formatting
    doc.preamble.append(RenewCommand("\\arraystretch", definition="0.85"))
    doc.preamble.append(Command("arrayrulecolor", "cardborder"))
    doc.preamble.append(SetLength("\\arrayrulewidth", "1pt"))
    doc.preamble.append(SetLength("\\tabcolsep", "0pt"))
    # Column types for spell stat table.
    # ColumnType wraps modifications as >{...\arraybackslash}base which breaks
    # when the modification string already contains >{}. Use NoEscape directly.
    # Register C and D with pylatex's column-letter set so Tabularx validates correctly.
    COLUMN_LETTERS.update({"C", "D"})
    doc.preamble.append(
        NoEscape(r"\newcolumntype{C}{>{\hspace{2pt}\centering\arraybackslash}X}")
    )
    doc.preamble.append(
        NoEscape(
            r"\newcolumntype{D}{>{\hspace{2pt}\centering\arraybackslash}X<{\hspace{2pt}}}"
        )
    )
    doc.preamble.append(
        NoEscape(
            r"\newcolumntype{D}{>{\hspace{2pt}\centering\arraybackslash}X<{\hspace{2pt}}}"
        )
    )


def add_feat_preamble(doc: Document, size: CardSize) -> None:
    """Install preamble for feat cards (purple accent)."""
    _common_packages(doc)
    _setmainfont(doc)
    doc.packages.add(Package("tcolorbox"))
    doc.preamble.append(Command("tcbuselibrary", "skins"))
    # Colors — purple accent
    doc.add_color("cardbg", "HTML", "F2EBD9")
    doc.add_color("cardborder", "HTML", "8E44AD")
    doc.add_color("metatext", "HTML", "8E44AD")
    doc.add_color("cardtext", "HTML", "000000")
    # Dimensions
    _card_dimension_lengths(doc, size)
    # Card text size
    doc.preamble.append(
        ProvideCommand(
            "\\cardtextsize",
            definition=r"\fontsize{6pt}{7.5pt}\selectfont",
        )
    )
    # Feat label command
    doc.preamble.append(
        ProvideCommand(
            "\\featlabel",
            nargs=1,
            definition=(
                r"{\color{metatext}\textbf{\fontsize{7pt}{8.5pt}\selectfont #1}}\par"
            ),
        )
    )


def add_feature_preamble(doc: Document, size: CardSize) -> None:
    """Install preamble for class feature cards (blue/purple accent)."""
    _common_packages(doc)
    _setmainfont(doc)
    doc.packages.add(Package("tcolorbox"))
    doc.preamble.append(Command("tcbuselibrary", "skins"))
    # Colors — same as feats (purple)
    doc.add_color("cardbg", "HTML", "F2EBD9")
    doc.add_color("cardborder", "HTML", "8E44AD")
    doc.add_color("metatext", "HTML", "8E44AD")
    doc.add_color("cardtext", "HTML", "000000")
    # Dimensions
    _card_dimension_lengths(doc, size)
    # Card text size
    doc.preamble.append(
        ProvideCommand(
            "\\cardtextsize",
            definition=r"\fontsize{6pt}{7.5pt}\selectfont",
        )
    )
    # Feat label command (reused for class feature header line)
    doc.preamble.append(
        ProvideCommand(
            "\\featlabel",
            nargs=1,
            definition=(
                r"{\color{metatext}\textbf{\fontsize{7pt}{8.5pt}\selectfont #1}}\par"
            ),
        )
    )


def add_racial_feature_preamble(doc: Document, size: CardSize) -> None:
    """Install preamble for racial feature cards (purple accent)."""
    # Same as feat preamble for now
    add_feat_preamble(doc, size)


_PREAMBLE_BUILDERS = {
    CardType.SPELL: add_spell_preamble,
    CardType.FEAT: add_feat_preamble,
    CardType.FEATURE: add_feature_preamble,
    CardType.RACIAL_FEATURE: add_racial_feature_preamble,
}


def add_preamble(doc: Document, size: CardSize, card_type: CardType) -> None:
    """Dispatch to the correct preamble builder by card type."""
    builder = _PREAMBLE_BUILDERS.get(card_type, add_spell_preamble)
    builder(doc, size)
