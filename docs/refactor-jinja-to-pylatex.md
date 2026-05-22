# Refactoring Plan: Jinja2 → PyLaTeX

Convert the current Jinja2 template system to a pure-Python class hierarchy using PyLaTeX.

## Guiding Principle

Every LaTeX construct currently in Jinja2 templates maps to a PyLaTeX class or a custom `Environment`/`CommandBase` subclass. **Zero `NoEscape` in card interiors.** Conditional logic moves from Jinja2 `{% if %}` to Python `if/else`.

---

## New Package Structure

```
src/ttrpg_cards/latex/
  __init__.py             → re-exports public API
  config.py               → colors, dimensions, font path, card sizes
  commands.py             → ProvideCommand, NewCommand, NewLength, SetLength,
                            RenewCommand, TColorBox
  preamble.py             → assemble_preamble() helper that installs all
                            \providecommand, \setlength, packages, colors,
                            ColumnType, and textpos module lengths
  card_base.py            → CardInteriorBuilder (shared minipage + footer logic)
  spell_card.py           → SpellInteriorBuilder, SpellSingleCard
  feat_card.py            → FeatInteriorBuilder, FeatSingleCard
  class_feature_card.py   → ClassFeatureInteriorBuilder, ClassFeatureSingleCard
  racial_feature_card.py  → RacialFeatureInteriorBuilder, RacialFeatureSingleCard
  page_layout.py          → MultiCardDocument (textpos grid, \textblock placement)
```

Remaining in `templates/__init__.py` (or moved to `latex/`):

- `_strip_5etools_tags()` — pure text processing
- `_clean_entries()` — text processing (calls strip then escape)
- `_flatten_feat_entries()` — struct traversal
- `_format_prerequisite()`, `_format_ability()` — formatting functions
- `_effective_char_count()`, `_find_split_point()` — overflow detection

---

## Custom Command Classes (in `commands.py`)

```python
from pylatex.base_classes.command import CommandBase
from pylatex.base_classes.containers import Environment
from pylatex.package import Package


class ProvideCommand(CommandBase):
    """\providecommand{name}[nargs]{definition}"""
    _latex_name = "providecommand"

    def __init__(self, name: str, nargs: int | None = None, definition: str = ""):
        super().__init__(arguments=name, options=nargs, extra_arguments=definition)


class NewCommand(CommandBase):
    """\newcommand{name}[nargs]{definition}"""
    _latex_name = "newcommand"

    def __init__(self, name: str, nargs: int | None = None, definition: str = ""):
        super().__init__(arguments=name, options=nargs, extra_arguments=definition)


class NewLength(CommandBase):
    """\newlength{name}"""
    _latex_name = "newlength"

    def __init__(self, name: str):
        super().__init__(arguments=name)


class SetLength(CommandBase):
    """\setlength{name}{value}"""
    _latex_name = "setlength"

    def __init__(self, name: str, value: str):
        super().__init__(arguments=[name, value])


class RenewCommand(CommandBase):
    """\renewcommand{name}[nargs]{definition}"""
    _latex_name = "renewcommand"

    def __init__(self, name: str, nargs: int | None = None, definition: str = ""):
        super().__init__(arguments=name, options=nargs, extra_arguments=definition)


class TColorBox(Environment):
    """\begin{tcolorbox}[...] ... \end{tcolorbox}"""
    _latex_name = "tcolorbox"
    packages = [Package("tcolorbox")]
```

---

## LaTeX → PyLaTeX Mapping

### Preamble Commands (once, in `preamble.py`)

| LaTeX | PyLaTeX |
|---|---|
| `\providecommand{\cardtextsize}{\fontsize{6pt}{7.5pt}\selectfont}` | `ProvideCommand("\\cardtextsize", definition=r"\fontsize{6pt}{7.5pt}\selectfont")` |
| `\providecommand{\statlabel}[1]{...}` | `ProvideCommand("\\statlabel", nargs=1, definition=r"...")` |
| `\providecommand{\statvalue}[1]{...}` | `ProvideCommand("\\statvalue", nargs=1, definition=r"...")` |
| `\providecommand{\featlabel}[1]{...}` | `ProvideCommand("\\featlabel", nargs=1, definition=r"...")` |
| `\newcolumntype{C}{>{\hspace{2pt}\centering\arraybackslash}X}` | `ColumnType("C", "X", r">{\hspace{2pt}\centering\arraybackslash}")` |
| `\newcolumntype{D}{>{\hspace{2pt}\centering\arraybackslash}X<{\hspace{2pt}}}` | `ColumnType("D", "X", r">{\hspace{2pt}\centering\arraybackslash}<{\hspace{2pt}}")` |
| `\renewcommand{\arraystretch}{0.85}` | `RenewCommand("\\arraystretch", definition="0.85")` |
| `\arrayrulecolor{cardborder}` | `Command("arrayrulecolor", "cardborder")` |
| `\setlength{\arrayrulewidth}{1pt}` | `SetLength("\\arrayrulewidth", "1pt")` |
| `\setlength{\tabcolsep}{0pt}` | `SetLength("\\tabcolsep", "0pt")` |
| `\definecolor{cardbg}{HTML}{F2EBD9}` | `doc.add_color("cardbg", "HTML", "F2EBD9")` |
| `\usepackage[absolute,overlay]{textpos}` | `Package("textpos", options=["absolute", "overlay"])` |
| `\setlength{\TPHorizModule}{\cardw + \cgap}` | `SetLength("\\TPHorizModule", r"\cardw + \cgap")` |
| `\setlength{\TPVertModule}{\cardh + \cgap}` | `SetLength("\\TPVertModule", r"\cardh + \cgap")` |
| `\newlength{\cardw}\setlength{\cardw}{63.5mm}` | `NewLength("\\cardw")` then `SetLength("\\cardw", "63.5mm")` |
| `\newlength{\tcbinnerleft}\setlength{\tcbinnerleft}{1.5mm}` | `NewLength("\\tcbinnerleft")` then `SetLength("\\tcbinnerleft", "1.5mm")` |
| `\usepackage{enumitem}` | `Package("enumitem")` |
| `\setlist[itemize]{nosep}` | `Command("setlist", arguments="[itemize]{nosep}")` |
| `\setlist[enumerate]{nosep}` | `Command("setlist", arguments="[enumerate]{nosep}")` |

Note: `\renewcommand{\arraystretch}`, `\arrayrulecolor`, `\setlength{\arrayrulewidth}`, `\setlength{\tabcolsep}`, and the `ColumnType` definitions go in the **preamble** (one shot), not inside each card interior. The `ColumnType` class wraps `\newcolumntype`, keeping column modifier `\hspace{2pt}` as a raw LaTeX specifier since it's embedded in column definition syntax where PyLaTeX objects cannot substitute.

Note: `\setlist[itemize]{nosep}` and `\setlist[enumerate]{nosep}` install tight-spacing list defaults for card interior lists. Because `enumitem` uses keys, `nosep` sets `itemsep`, `parsep`, `topsep`, and `partopsep` to zero for those list types. These are set in the preamble once, not per-card.

### Inside Card Interiors (full decomposition)

| LaTeX | PyLaTeX |
|---|---|
| `\begin{minipage}[t][\cardinnerh][t]{\linewidth}` | `MiniPage(pos="t", height=r"\cardinnerh", width=r"\linewidth", content_pos="t")` |
| `\begin{center}\small\textbf{\color{cardtext}NAME}\end{center}` | `with mp.create(Center()): mp.append(Command("small")); mp.append(bold(TextColor("cardtext", name)))` |
| `\vspace{-3mm}` | `VerticalSpace("-3mm")` |
| `\hspace*{-\tcbinnerleft}` | `HorizontalSpace(r"-\tcbinnerleft")` (generates `\hspace*{size}` via `star=True` default) |
| `\begin{tabularx}{C|D}{...}` | `Tabularx("C|D", width_argument=...)` — column types `C`/`D` defined via `ColumnType` in preamble |
| `\hline` | `table.add_hline()` |
| `cell1 & cell2 \\` | `table.add_row(NoEscape(r"\statlabel{CT}\statvalue{1 action}"), ...)` |
| `\vspace{0.2mm}` | `VerticalSpace("0.2mm")` |
| `{\color{cardtext}\cardtextsize <<entries>>}` | `TextColor("cardtext", Command("cardtextsize"), NoEscape(entries))` |
| `\vfill` | `HFill()` |
| `{\color{cardborder}\rule{...}{...}}` | `TextColor("cardborder", Command("rule", arguments=[width, thickness]))` |
| `\par\nobreak\nointerlineskip\vspace{1mm}` | `Command("par")`, `Command("nobreak")`, `Command("nointerlineskip")`, `VerticalSpace("1mm")` |
| `\textbf{<<footer>>}\hfill{}<<level>>` | `bold(NoEscape(footer))`, `HFill()`, `NoEscape(level)` |
| `\textit{<<material>>}` | `italic(NoEscape(material))` |
| `\ifthenelse{\equal{<<m>>}{}}{}{...}` | Python `if slot.material:` |
| `<% if prerequisite %>...<% endif %>` | Python `if prereq:` |

### Multi-Page Document (textpos-based)

| LaTeX | PyLaTeX |
|---|---|
| `\documentclass{article}` | `Document(documentclass="article")` |
| `\usepackage[...]{geometry}` | `geometry_options={"paperwidth": "279.4mm", ...}` |
| `\usepackage{fontspec}` | `doc.packages.add(Package("fontspec"))` |
| `\setmainfont[...]{OpenDyslexic}` | `Command("setmainfont", options=..., arguments="OpenDyslexic-Regular")` in preamble |
| `\usepackage[absolute,overlay]{textpos}` | `Package("textpos", options=["absolute", "overlay"])` |
| `\begin{textblock}{1}(col,row)...\end{textblock}` | `TextBlock(width=1, horizontal_pos=col, vertical_pos=row)` as context manager |
| `\begin{tcolorbox}[...]...\end{tcolorbox}` | `TColorBox(options=...)` as context manager |
| `\setlength{\TPHorizModule}{...}` | `SetLength("\\TPHorizModule", ...)` in preamble |
| `\clearpage` | `NewPage()` |
| `\pagestyle{empty}` | `doc.change_document_style("empty")` |

---

## `PreambleBuilder` (in `preamble.py`)

```python
from pylatex import Command, NoEscape
from pylatex.package import Package
from pylatex.table import ColumnType

from .commands import (
    ProvideCommand, NewLength, SetLength, RenewCommand,
)


def add_spell_preamble(doc: Document, size: CardSize) -> None:
    """Install all preamble commands/packages for spell cards."""
    card_w, card_h, card_inner_h, gutter, tcb_inner = _card_dimensions(size)

    # Packages
    doc.packages.add(Package("fontspec"))
    doc.packages.add(Package("xcolor"))
    doc.packages.add(Package("tcolorbox"))
    doc.packages.add(Package("calc"))
    doc.packages.add(Package("array"))
    doc.packages.add(Package("tabularx"))
    doc.packages.add(Package("colortbl"))
    doc.packages.add(Package("textpos", options=["absolute", "overlay"]))
    doc.packages.add(Package("enumitem"))
    doc.preamble.append(Command("setlist", arguments="[itemize]{nosep}"))
    doc.preamble.append(Command("setlist", arguments="[enumerate]{nosep}"))

    # fonts
    doc.preamble.append(Command(
        "setmainfont",
        options=[
            "Path=" + FONT_DIR + "/",
            "Extension=.otf",
            "UprightFont=OpenDyslexic-Regular",
            "BoldFont=OpenDyslexic-Bold",
            "ItalicFont=OpenDyslexic-Italic",
            "BoldItalicFont=OpenDyslexic-BoldItalic",
        ],
        arguments="OpenDyslexic-Regular",
    ))

    # Colors
    doc.add_color("cardbg", "HTML", "F2EBD9")
    doc.add_color("cardborder", "HTML", "C03E2E")
    doc.add_color("metatext", "HTML", "C03E2E")
    doc.add_color("cardtext", "HTML", "000000")

    # Card dimensions
    doc.preamble.append(NewLength("\\cardw"))
    doc.preamble.append(SetLength("\\cardw", card_w))
    doc.preamble.append(NewLength("\\cardh"))
    doc.preamble.append(SetLength("\\cardh", card_h))
    doc.preamble.append(NewLength("\\cardinnerh"))
    doc.preamble.append(SetLength("\\cardinnerh", card_inner_h))
    doc.preamble.append(NewLength("\\tcbinnerleft"))
    doc.preamble.append(SetLength("\\tcbinnerleft", tcb_inner))

    # Textpos grid module (card + gutter width / height per cell)
    doc.preamble.append(NewLength("\\cgap"))
    doc.preamble.append(SetLength("\\cgap", gutter))
    doc.preamble.append(SetLength(
        "\\TPHorizModule", r"\cardw + \cgap",
    ))
    doc.preamble.append(SetLength(
        "\\TPVertModule", r"\cardh + \cgap",
    ))

    # Table / interior macros
    # \cardtextsize is defined here as a fallback for \statvalue. Each card
    # interior overrides it via \renewcommand at the start (see Option C2).
    doc.preamble.append(ProvideCommand(
        "\\cardtextsize",
        definition=r"\fontsize{6pt}{7.5pt}\selectfont",
    ))
    doc.preamble.append(ProvideCommand(
        "\\statlabel", nargs=1,
        definition=(
            r"{\color{metatext}\textbf{\fontsize{7pt}{8.5pt}\selectfont #1}}"
            r"\par\vspace{-1.5mm}"
        ),
    ))
    doc.preamble.append(ProvideCommand(
        "\\statvalue", nargs=1,
        definition=r"{\color{cardtext}\cardtextsize #1}",
    ))
    doc.preamble.append(RenewCommand("\\arraystretch", definition="0.85"))
    doc.preamble.append(Command("arrayrulecolor", "cardborder"))
    doc.preamble.append(SetLength("\\arrayrulewidth", "1pt"))
    doc.preamble.append(SetLength("\\tabcolsep", "0pt"))
    doc.preamble.append(ColumnType(
        "C", "X", r">{\hspace{2pt}\centering\arraybackslash}",
    ))
    doc.preamble.append(ColumnType(
        "D", "X", r">{\hspace{2pt}\centering\arraybackslash}<{\hspace{2pt}}",
    ))

    # Styles
    doc.change_length("\\parindent", "0pt")
    doc.preamble.append(Command("tcbuselibrary", "skins"))
```

---

## Card Interior Layout Options

Three approaches were considered for card interior positioning. Option C was chosen.

### Option C (Chosen): Fix spacing, adaptive font sizing, height-based overflow

Three sub-components:

#### C1. Fix `\begin{center}` spacing leak

Keep `Center()` wrapper in card interiors. Set `\topsep` and `\partopsep`
to `0pt` once in the preamble to eliminate the extra padding that currently
requires `\vspace{-3mm}` corrections.

**Changes to `SpellInteriorBuilder`:**
- **Title block**: keep `Center()` wrapper, remove `\vspace{-3mm}` cleanup
- **Stat table**: keep as-is (tabularx is deterministic)
- **Material separator rule**: replace `\par\nobreak\nointerlineskip\vspace{...}` with
  `VerticalSpace("1mm")` (starred `\vspace*` never collapses at page breaks)
- **Entries**: `ListEntry` items rendered as `\begin{itemize}[nosep] ... \end{itemize}`
  via `enumitem` — tight-spacing lists instead of flat text
- **Footer**: same treatment — `VerticalSpace("1mm")` instead of the
  `\par\nobreak\nointerlineskip` chain

**Changes to `FeatInteriorBuilder`:**
- **Title**: keep `Center()`, no `\vspace{-6mm}` needed once `\topsep`/`\partopsep` are `0pt`
- **Prerequisite/Ability section**: use `\vspace*{0.5mm}` between rules instead of
  `\par\nobreak\nointerlineskip\vspace{0.5mm}`
- **Entries**: `\tiny` font stays (feat cards use smaller text, not `\cardtextsize`)
- **Footer**: same `VerticalSpace` cleanup

**Preamble** — `\setlength{\topsep}{0pt}` and `\setlength{\partopsep}{0pt}`.

#### C2. Adaptive font sizing + tighter leading

At slot-build time (Python), pick the largest font size where entries fit.

```python
# Candidate sizes (font_pt, baselineskip_pt, leading_ratio)
# Tighter leading fits more lines without shrinking characters.
_FONT_CANDIDATES = [
    (8.0, 9.0),    # ratio 1.125
    (7.5, 8.5),    # ratio 1.133
    (7.0, 8.0),    # ratio 1.143
    (6.5, 7.5),    # ratio 1.154
    (6.0, 7.0),    # ratio 1.167 — current baseline is 7.5pt (ratio 1.25)
    (5.5, 6.5),    # ratio 1.182
    (5.0, 6.0),    # ratio 1.2
]
```

**Estimation per candidate**:
```python
def estimate_lines(entries: str, font_pt: float, line_pt: float,
                   card_width_pt: float, avg_glyph_em: float) -> int:
    """Estimate number of lines entries will occupy at given font size."""
    glyph_width_pt = font_pt * avg_glyph_em
    chars_per_line = card_width_pt / glyph_width_pt
    eff_chars = _effective_char_count(entries)
    return math.ceil(eff_chars / chars_per_line)
```

**Overflow detection**: compute available height for entries from card dimensions
minus fixed sections (title, stat table, material component, footer). Pick the
largest candidate where `lines * line_pt ≤ available_pt`. If none fits, fall back
to card splitting.

**Slot data** stores `font_pt` and `baselineskip_pt`; the builder renders as
`\fontsize{<<font_pt>>pt}{<<baselineskip_pt>>pt}\selectfont`.

#### C3. Height-based overflow detection replaces static thresholds

The old `_MAX_ENTRIES_CHARS` dict of magic numbers is replaced by computed
available height:

```python
def available_entries_height(card_h: float, card_inner_h: float,
                             has_material: bool, card_type: CardType) -> float:
    """Return available height in points for entries section."""
    h = card_inner_h
    h -= TITLE_HEIGHT        # center text + rule
    if card_type == CardType.SPELL:
        h -= STAT_TABLE_HEIGHT   # tabularx + hlines
        h -= FOOTER_HEIGHT
        if has_material:
            h -= MATERIAL_SECTION_HEIGHT  # italic line + rule
    else:
        h -= FEAT_HEADER_HEIGHT if has_prereq_or_ability else 0
        h -= FOOTER_HEIGHT
    return h
```

This adapts automatically to card size, card type, and content structure.
No more manual tuning of per-combination thresholds.

**Where flow layout stays**: `MiniPage[t][\cardinnerh][t]{\linewidth}` + `\vfill`
remains — entries still flex to fill space, footer reaches bottom. The page-level
`TextBlock` grid is unchanged.

### Option A (Deferred)

Fixed-height segments in MiniPage. Title, stat table, and footer each get a
preamble-assigned height register. Entries fill remaining height:
```latex
\setlength{\entriesheight}{\dimexpr\cardinnerh-\titleh-\tableh-\footerh\relax}
```
Entries that exceed `\entriesheight` trigger Python card-splitting (already implemented).

**Deferred because**: adds significant preamble complexity, and the `\center` spacing
hacks in the current templates are fixable with simpler changes (Option C).

### Option B (Deferred)

Full `abspos` / coffin-based interior. Each section placed at absolute coordinates
within the card via `\absput[tl, x=..., y=...]{content}`. Card frame remains a
`TColorBox` from the page grid; contents use `abspos` for pin-point positioning.

**Deferred because**: PyLaTeX has no `abspos` wrapper (requires `NoEscape` or custom
`Environment`), entries still need a bounded `\parbox` to avoid footer collision,
and Option C achieves the same practical fix with far less complexity.

---

## Card Interior Builder Pattern

```python
class SpellInteriorBuilder:
    """Builds the interior of a spell card (inside tcolorbox/minipage)."""

    def __init__(self, slot: CardSlot):
        self.slot = slot

    def build(self, container: Container) -> None:
        """Populate a document/container with interior elements."""
        with container.create(MiniPage(
            pos="t", height=r"\cardinnerh",
            width=r"\linewidth", content_pos="t",
        )) as mp:
            self._add_title(mp)
            self._add_stat_table(mp)
            self._add_material_component(mp)
            self._add_entries(mp)
            self._add_footer(mp)

    def _set_font_size(self, container: Container) -> None:
        """Override \\cardtextsize with this card's chosen font/metric."""
        container.append(RenewCommand(
            "\\cardtextsize",
            definition=(
                rf"\fontsize{{{self.slot.font_pt}pt}}"
                rf"{{{self.slot.baselineskip_pt}pt}}\selectfont"
            ),
        ))

    def _add_title(self, mp: Container) -> None:
        self._set_font_size(mp)
        with mp.create(Center()):
            mp.append(Command("small"))
            mp.append(bold(TextColor("cardtext", self.slot.name)))
        # No \vspace correction needed — \topsep/\partopsep are 0pt (Option C1)

    def _add_stat_table(self, mp: Container) -> None:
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
                NoEscape(r"\statlabel{Components}\statvalue{" + self.slot.components + "}"),
                NoEscape(r"\statlabel{Duration}\statvalue{" + self.slot.duration + "}"),
            )
            table.add_hline()
        mp.append(VerticalSpace("0.2mm"))

    def _add_material_component(self, mp: Container) -> None:
        if self.slot.material:
            mp.append(TextColor(
                "cardtext",
                Command("cardtextsize"),
                italic(NoEscape(self.slot.material)),
            ))
            mp.append(VerticalSpace("0.5mm"))
            self._add_rule(mp)
            mp.append(VerticalSpace("0.5mm"))

    def _add_entries(self, mp: Container) -> None:
        for entry in self.slot.entries:
            if isinstance(entry, TextEntry):
                mp.append(TextColor(
                    "cardtext", Command("cardtextsize"),
                    NoEscape(entry.text),
                ))
                mp.append(Command("par"))
            elif isinstance(entry, ListEntry):
                with mp.create(Itemize(options="nosep")) as it:
                    for item in entry.items:
                        it.add_item(NoEscape(
                            r"{\color{cardtext}\cardtextsize " + item + r"}",
                        ))
        mp.append(HFill())

    def _add_rule(self, mp: Container) -> None:
        mp.append(HorizontalSpace(r"-\tcbinnerleft"))
        mp.append(TextColor("cardborder", Command(
            "rule",
            arguments=[NoEscape(r"\dimexpr\linewidth+2\tcbinnerleft\relax"), "1pt"],
        )))

    def _add_footer(self, mp: Container) -> None:
        self._add_rule(mp)
        mp.append(VerticalSpace("0.5mm"))
        mp.append(TextColor(
            "cardtext",
            Command("cardtextsize"),
            bold(NoEscape(self.slot.footer)),
        ))
        mp.append(HFill())
        mp.append(NoEscape(self.slot.level))
        mp.append(VerticalSpace("0.5mm"))
```

---

## Single-Card Documents

```python
class SpellSingleCard:
    """Full single-card document (for test/standalone output)."""

    def __init__(self, spell: Spell, size: CardSize):
        self.doc = self._build_document(spell, size)

    def _build_document(self, spell: Spell, size: CardSize) -> Document:
        doc = Document(
            documentclass="article",
            geometry_options={
                "margin": "0mm",
                "paperwidth": MTG_WIDTH if size == CardSize.MTG
                              else THREE_BY_FIVE_WIDTH,
                "paperheight": MTG_HEIGHT if size == CardSize.MTG
                               else THREE_BY_FIVE_HEIGHT,
            },
            fontenc=None, inputenc=None,
            lmodern=False, textcomp=False,
            page_numbers=False, indent=False,
        )
        add_spell_preamble(doc, size)
        card_slot = slot_from_spell(spell, size)
        SpellInteriorBuilder(card_slot).build(doc)
        doc.change_document_style("empty")
        return doc

    def write_tex(self, path: str) -> None:
        self.doc.generate_tex(path)

    def write_pdf(self, path: str) -> None:
        self.doc.generate_pdf(
            path, compiler="xelatex",
            clean_tex=False, clean=False,
            compiler_args=["-interaction=nonstopmode"],
        )
```

---

## Multi-Card Page Layout

Using `textpos` (`TextBlock` in PyLaTeX) instead of TikZ. Advantages:
- **Single-pass compilation** — `textblock` works in one xelatex run (TikZ `remember picture` requires two)
- **`TextBlock` is already in PyLaTeX** — no custom preamble macros (`\card`, `\blankcard`, `\cardslot` are eliminated)
- **Cards build directly into the document** — no `Fragment.dumps()` round-trip; the `TColorBox` environment wraps the `TextBlock` content inline

```python
from pylatex import Document, NewPage, Package, Command
from pylatex.position import TextBlock
from pylatex.utils import NoEscape

from .commands import TColorBox, SetLength, NewLength
from .card_base import CardSlot


CARDS_PER_PAGE = {CardSize.MTG: 8, CardSize.THREE_BY_FIVE: 4}

# (col, row) grid positions for each card size
GRID_POSITIONS = {
    CardSize.MTG: [(0,0), (1,0), (2,0), (3,0),
                   (0,1), (1,1), (2,1), (3,1)],
    CardSize.THREE_BY_FIVE: [(0,0), (1,0), (0,1), (1,1)],
}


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
    def _create_base_document(size: CardSize) -> Document:
        """Build the document shell with geometry and preamble."""
        if size == CardSize.MTG:
            doc = Document(
                documentclass="article",
                geometry_options={
                    "paperwidth": "279.4mm",
                    "paperheight": "215.9mm",
                    "margin": "0mm",
                },
                fontenc=None, inputenc=None,
                lmodern=False, textcomp=False,
                page_numbers=False, indent=False,
            )
        else:
            doc = Document(
                documentclass="article",
                geometry_options={
                    "paperwidth": "215.9mm",
                    "paperheight": "279.4mm",
                    "margin": "0mm",
                },
                fontenc=None, inputenc=None,
                lmodern=False, textcomp=False,
                page_numbers=False, indent=False,
            )
        add_spell_preamble(doc, size)
        doc.change_document_style("empty")
        return doc

    def _build_document(self, slots: list[CardSlot]) -> Document:
        doc = self._create_base_document(self.size)
        per_page = CARDS_PER_PAGE[self.size]
        pages = [slots[i:i + per_page]
                 for i in range(0, len(slots), per_page)]
        for i, page_slots in enumerate(pages):
            if i > 0:
                doc.append(NewPage())
            self._add_page(doc, page_slots)
        return doc

    def _add_page(
        self, doc: Document, page_slots: list[CardSlot]
    ) -> None:
        positions = GRID_POSITIONS[self.size]

        for (col, row), slot in zip(positions, page_slots):
            # Place each card at its grid position
            with doc.create(TextBlock(
                width=1,
                horizontal_pos=col,
                vertical_pos=row,
            )):
                with doc.create(TColorBox(options={
                    "width": r"\cardw",
                    "height": r"\cardh",
                    "colback": "cardbg",
                    "colframe": "cardborder",
                    "boxrule": "1.5pt" if self.size == CardSize.MTG else "2pt",
                    "arc": "2mm" if self.size == CardSize.MTG else "3mm",
                    "boxsep": "0mm",
                    "left": "1.5mm" if self.size == CardSize.MTG else "2mm",
                    "right": "1.5mm" if self.size == CardSize.MTG else "2mm",
                    "top": "1.5mm" if self.size == CardSize.MTG else "2mm",
                    "bottom": "1.5mm" if self.size == CardSize.MTG else "2mm",
                    "valign": "top",
                    "enhanced": None,
                    "clip upper": "true",
                })):
                    slot.builder_cls(slot).build(doc)

        # Pad remaining grid positions with blank cards
        for pos in positions[len(page_slots):]:
            col, row = pos
            with doc.create(TextBlock(width=1, horizontal_pos=col, vertical_pos=row)):
                with doc.create(TColorBox(options={
                    "width": r"\cardw",
                    "height": r"\cardh",
                    "colback": "cardbg",
                    "colframe": "cardbg",
                    "boxrule": "0pt",
                    "arc": "2mm" if self.size == CardSize.MTG else "3mm",
                })):
                    pass  # empty box

    def write_tex(self, path: str) -> None:
        self.doc.generate_tex(path)

    def write_pdf(self, path: str) -> None:
        self.doc.generate_pdf(
            path, compiler="xelatex",
            clean_tex=False, clean=False,
            compiler_args=["-interaction=nonstopmode"],
        )
```

---

## Structured Entry Models

Replace `CardSlot.entries: str` (flat string) with typed entry dataclasses, so that list structure from 5etools data is preserved and rendered as LaTeX `itemize` environments with tight spacing via `enumitem`.

```python
# In models.py

from __future__ import annotations
from dataclasses import dataclass


@dataclass
class TextEntry:
    """A plain-text paragraph."""
    text: str


@dataclass
class ListEntry:
    """A bullet list of items."""
    items: list[str]


Entry = TextEntry | ListEntry
```

**Pipeline change:** `_spell_to_model()` / feat processing produces `list[Entry]` instead of `list[str]`. In the slot-builder function (`slot_from_spell()` / `_feat_to_slot()`), entries pass through `_clean_entry_text()` for escaping but remain structured rather than being joined into a single string.

**Rendering:** The builder iterates the entry list and renders each:
- `TextEntry` → plain `\cardtextsize` text appended with `\par` separator
- `ListEntry` → `\begin{itemize}[nosep] \item ... \end{itemize}` with each item as `\cardtextsize` text

---

## `CardSlot` Type (replaces `_SlotProxy`)

```python
from dataclasses import dataclass, field
from typing import ClassVar
from ..models import CardSize, CardType, Entry


@dataclass
class CardSlot:
    name: str
    time: str = ""
    range: str = ""
    components: str = ""
    duration: str = ""
    material: str = ""
    entries: list[Entry] = field(default_factory=list)
    footer: str = ""
    level: str = ""
    source: str = ""
    prerequisite: str = ""
    ability: str = ""
    class_line: str = ""
    race_line: str = ""
    font_pt: float = 6.0       # chosen at slot-build time (Option C2)
    baselineskip_pt: float = 7.0  # tighter leading per Option C2
    builder_cls: ClassVar[type] = None  # set by subclass
    size: CardSize = CardSize.MTG
    card_type: CardType = CardType.SPELL
```

---

## `CardInteriorBuilder` Base (in `card_base.py`)

```python
from abc import ABC, abstractmethod
from pylatex import Container, Fragment, Command
from pylatex.utils import NoEscape
from pylatex.position import HorizontalSpace
from pylatex.basic import HFill, TextColor


class CardInteriorBuilder(ABC):
    """Base class for card interior builders."""

    def __init__(self, slot: CardSlot):
        self.slot = slot

    @abstractmethod
    def build(self, container: Container) -> None: ...

    def dumps(self) -> str:
        """Render interior to a standalone LaTeX string.
        Used for single-card documents where no textpos grid is needed."""
        frag = Fragment()
        self.build(frag)
        return frag.dumps()

    def _add_rule(self, container: Container) -> None:
        container.append(HorizontalSpace(r"-\tcbinnerleft"))
        container.append(TextColor("cardborder", Command(
            "rule",
            arguments=[NoEscape(r"\dimexpr\linewidth+2\tcbinnerleft\relax"), "1pt"],
        )))

    def _add_footer_bar(self, container: Container) -> None:
        self._add_rule(container)
        container.append(Command("par"))
        container.append(Command("nobreak"))
        container.append(Command("nointerlineskip"))
        container.append(VerticalSpace("1mm"))
```

---

## `_card_dimensions()` Helper (in `config.py`)

```python
from ..models import CardSize


def card_dimensions(size: CardSize) -> tuple[str, str, str, str, str]:
    """Return (card_width, card_height, card_inner_height, gutter, tcb_inner_left)."""
    if size == CardSize.MTG:
        return ("63.5mm", "88.9mm", r"\dimexpr\cardh-3mm-3pt\relax",
                "2.646mm", "1.5mm")
    return ("76.2mm", "127mm", r"\dimexpr\cardh-4mm-4pt\relax",
            "2.646mm", "2mm")


CARD_FRAME_OPTIONS = {
    CardSize.MTG: {
        "boxrule": "1.5pt",
        "arc": "2mm",
        "left": "1.5mm", "right": "1.5mm",
        "top": "1.5mm", "bottom": "1.5mm",
    },
    CardSize.THREE_BY_FIVE: {
        "boxrule": "2pt",
        "arc": "3mm",
        "left": "2mm", "right": "2mm",
        "top": "2mm", "bottom": "2mm",
    },
}


PAGE_GEOMETRY = {
    CardSize.MTG: {
        "paperwidth": "279.4mm",
        "paperheight": "215.9mm",  # letter landscape
    },
    CardSize.THREE_BY_FIVE: {
        "paperwidth": "215.9mm",
        "paperheight": "279.4mm",  # letter portrait
    },
}
```

---

## Migration Steps

| Step | Change | Files |
|---|---|---|---|
| 1 | Create `src/ttrpg_cards/latex/__init__.py` | New |
| 2 | `config.py` — constants (`card_dimensions()`, `CARD_FRAME_OPTIONS`, `PAGE_GEOMETRY`, `FONT_DIR`) | New |
| 3 | `commands.py` — `ProvideCommand`, `NewCommand`, `NewLength`, `SetLength`, `RenewCommand`, `TColorBox` | New |
| 4 | `preamble.py` — `add_spell_preamble(doc, size)`, `add_feat_preamble(doc, size)` etc. (add `enumitem` + `\setlist`) | New |
| 5 | `models.py` — add `TextEntry`, `ListEntry`, `Entry` union type | models.py |
| 6 | `card_base.py` — `CardInteriorBuilder` ABC, `CardSlot` dataclass (`entries: list[Entry]`) | New |
| 7 | `spell_card.py` — `SpellInteriorBuilder` (with structured entries + `Itemize` for `ListEntry`), `SpellSingleCard` | New |
| 8 | `feat_card.py` — `FeatInteriorBuilder`, `FeatSingleCard` | New |
| 9 | `class_feature_card.py` — `ClassFeatureInteriorBuilder`, `ClassFeatureSingleCard` | New |
| 10 | `racial_feature_card.py` — `RacialFeatureInteriorBuilder`, `RacialFeatureSingleCard` | New |
| 11 | `page_layout.py` — `MultiCardDocument` (textpos grid, blank padding) | New |
| 12 | Update entry pipeline in `generator.py` — `_spell_to_model()` produces `list[TextEntry | ListEntry]` instead of flat `list[str]` | generator.py |
| 13 | Update feat/feature processing — `_flatten_feat_entries()` and slot builders produce structured entries | templates/__init__.py |
| 14 | Rewrite `generator.py` output — replace `render_document(...)` calls with `MultiCardDocument(slots, size).write_tex(path)` | generator.py |
| 15 | Strip `templates/__init__.py` — remove template rendering; keep only `_strip_5etools_tags()`, `_escape_latex()`, `_flatten_feat_entries()`, `_format_prerequisite()`, `_format_ability()`, `_effective_char_count()`, `_find_split_point()` | templates/__init__.py |
| 16 | Delete all 20 `.tex.jinja2` template files | templates/ |
| 17 | Remove `jinja2` from `pyproject.toml` dependencies | pyproject.toml |
| 18 | Run `ruff check .`, `uv run ty check`, `pytest` | Verify |

---

## What `NoEscape` Remains For

- Inside `add_row()` table cells — `\statlabel{...}` and `\statvalue{...}` are preamble commands whose arguments must be passed raw. No PyLaTeX object can decompose into `\statlabel{...}\statvalue{...}` as a single table cell.
- Within `ProvideCommand`/`NewCommand` `definition` strings — the macro body is necessarily raw LaTeX.
- `setmainfont` options/paths and `\dimexpr...` dimension expressions — these are LaTeX internals, not user text.
- Entry text inside `NoEscape()` — each `TextEntry.text` / `ListEntry.item` is already escaped by `_escape_latex()` in the pipeline; wrapping it in PyLaTeX that re-escapes would double-escape. So `NoEscape(text)` is correct for each piece.

Everything else structural (minipage, center, bold, italic, textcolor, hspace, vspace, tabularx, textblock, tcolorbox, hfill, par) uses proper PyLaTeX objects.

---

## Verification

- `ruff check .` — zero new warnings
- `uv run ty check` — no type regressions
- Generate `cards/phb_spells_mtg.tex`, diff against current output — identical
- Compile PDFs, visual diff — identical rendering
