# Refactor: LaTeX to Yattag + Weasyprint HTML/CSS Renderer

## Goal

Replace the PyLaTeX/LaTeX rendering layer (`src/ttrpg_cards/latex/`) with a pure-Python
HTML/CSS renderer using **yattag** for HTML construction and **weasyprint** for PDF output.

## Why Yattag

- Context manager indentation mirrors the DOM tree — you read nesting, not
  `SubElement()` call chains
- `text()` auto-escapes everything — no `html.escape()` call sites to audit
- Attributes as kwargs (`style='...'`) — no `attrib={...}` dicts
- `klass='card'` avoids the `class` keyword collision
- Pure Python, zero C extensions, single-file dependency

## New Module: `src/ttrpg_cards/renderer/`

```
src/ttrpg_cards/renderer/
  __init__.py     # exports render_pdf, render_html
  card_html.py    # CardSlot → HTML string (card interior)
  page_html.py    # list[CardSlot] → full HTML document with @page + grid
  render_pdf.py   # HTML string → PDF file via weasyprint
  styles.py       # CSS templates, color maps, dimension tables
```

## Architecture

```
CardSlot → card_html.render_card(slot) → HTML <div class="card">...</div>
card HTMLs → page_html.render_document(slots, size) → complete <html> document
complete HTML → render_pdf.write_pdf(html, path) → output.pdf
```

## Card HTML Structure (yattag)

```python
from yattag import Doc

doc, tag, text = Doc().tagtext()

def _card_inner(doc, tag, text, slot: CardSlot):
    """Build the interior of one card."""
    # Title
    with tag('div', klass='title'):
        with tag('div', style='text-align:center; font-weight:bold; ...'):
            text(slot.name)

    # Stat table (spells only) — full-bleed via negative margins
    if slot.card_type in (CardType.SPELL, CardType.SPELL_WITH_MATERIAL):
        _stat_table(doc, tag, text, slot)

    # Material component (spells, conditional)
    if slot.material:
        with tag('div', klass='material'):
            text(slot.material)

    # Header section (feats: prereq/ability, features: class/race lines)
    if slot.card_type == CardType.FEAT:
        _feat_header(doc, tag, text, slot)
    elif slot.card_type == CardType.FEATURE:
        _feature_header(doc, tag, text, slot)

    # Section rules between header and entries
    # ...

    # Entries — flex-grow: 1 to fill remaining space
    with tag('div', klass='entries', style='flex:1; overflow:hidden; ...'):
        for entry in slot.entries:
            if isinstance(entry, TextEntry):
                with tag('p'):
                    text(entry.text)
            elif isinstance(entry, ListEntry):
                with tag('ul'):
                    for item in entry.items:
                        with tag('li'):
                            text(item)

    # Footer — margin-top: auto to pin to bottom
    with tag('div', klass='footer', style='margin-top:auto; ...'):
        with tag('hr', style='...full-bleed...'):
            pass  # <hr> is self-closing in yattag
        with tag('div', style='display:flex; justify-content:space-between; ...'):
            with tag('span'):
                text(slot.footer)
            with tag('span'):
                text(slot.level)
```

## Stat Table (full-bleed example)

```python
def _stat_table(doc, tag, text, slot: CardSlot):
    """Full-bleed stat table extending past card padding."""
    style = (
        'width:calc(100% + 3mm); margin:0 -1.5mm; '
        'border-collapse:collapse; table-layout:fixed;'
    )
    with tag('table', klass='stats', style=style):
        # hline
        with tag('tr'):
            with tag('td', colspan='2', style='border-top:1pt solid #C03E2E'):
                pass
        # Row 1: Casting Time | Range
        with tag('tr'):
            with tag('td', style='border-right:1pt solid #C03E2E;'):
                with tag('div', klass='statlabel'):
                    text('Casting Time')
                with tag('div', klass='statvalue'):
                    text(slot.time)
            with tag('td'):
                with tag('div', klass='statlabel'):
                    text('Range')
                with tag('div', klass='statvalue'):
                    text(slot.range)
        # hline
        with tag('tr'):
            with tag('td', colspan='2', style='border-top:1pt solid #C03E2E'):
                pass
        # Row 2: Components | Duration
        with tag('tr'):
            with tag('td', style='border-right:1pt solid #C03E2E;'):
                with tag('div', klass='statlabel'):
                    text('Components')
                with tag('div', klass='statvalue'):
                    text(slot.components)
            with tag('td'):
                with tag('div', klass='statlabel'):
                    text('Duration')
                with tag('div', klass='statvalue'):
                    text(slot.duration)
        # hline
        with tag('tr'):
            with tag('td', colspan='2', style='border-top:1pt solid #C03E2E'):
                pass
```

## Page Composition

```python
def render_document(slots: list[CardSlot], size: CardSize, card_type: CardType) -> str:
    doc, tag, text = Doc().tagtext()
    doc.asis('<!DOCTYPE html>')
    with tag('html'):
        with tag('head'):
            with tag('style'):
                text(_page_css(size, card_type))
        with tag('body'):
            per_page = 8 if size == CardSize.MTG else 4
            pages = [slots[i:i+per_page] for i in range(0, len(slots), per_page)]
            for i, page_slots in enumerate(pages):
                with tag('div', klass='page'):
                    _render_page_cards(doc, tag, text, page_slots, size, per_page)
    return doc.getvalue()
```

Grid positioning uses absolute coordinates matching the current textpos offsets:

```python
GRID = [(0,0), (1,0), (2,0), (3,0), (0,1), (1,1), (2,1), (3,1)]  # MTG

for idx, slot in enumerate(page_slots):
    col, row = GRID[idx]
    left = col * (63.5 + 2.646)   # 0, 66.146, 132.292, 198.438 mm
    top  = row * (88.9 + 2.646)   # 0, 91.546 mm
```

## CSS Generation (`styles.py`)

```python
def _page_css(size: CardSize, card_type: CardType) -> str:
    card_w, card_h = (63.5, 88.9) if size == CardSize.MTG else (76.2, 127.0)
    pg_w, pg_h = (279.4, 215.9) if size == CardSize.MTG else (215.9, 279.4)
    gap = 2.646
    colors = _colors_for_type(card_type)

    return f"""
@page {{ size: {pg_w}mm {pg_h}mm; margin: 0; }}
body {{ margin: 0; }}
.page {{ position: relative; width: {pg_w}mm; height: {pg_h}mm; overflow: hidden; }}
.page:not(:last-child) {{ page-break-after: always; }}
.card {{
  position: absolute;
  width: {card_w}mm;
  height: {card_h}mm;
  border: 1.5pt solid {colors['border']};
  border-radius: 2mm;
  background: {colors['bg']};
  overflow: hidden;
  box-sizing: border-box;
}}
.card-inner {{
  padding: 1.5mm 1.5mm 0.5mm 1.5mm;
  display: flex;
  flex-direction: column;
  height: 100%;
  box-sizing: border-box;
  font-family: 'OpenDyslexic', serif;
  hyphens: auto;
}}
...
"""
```

## Changes to Existing Files

### `generator.py`

- `generate_spells()`, `generate_feats()`, etc.: replace
  `MultiCardDocument().write_tex()` + `render_pdf()` → `render_document()` +
  `write_pdf()`
- `_clean_entry_text()`: remove `escape_latex()` call —
  `strip_5etools_tags()` still needed as pre-step (yattag's `text()` handles
  final HTML escaping at render time)
- Remove: `from .latex import ...`, `validate_tex()`, `print_validation()`

### `pyproject.toml`

- Add: `"weasyprint>=62.0"`, `"yattag>=1.14.0"`
- Remove (after migration): `"pylatex>=1.4.2"`, `"rvid-tex-runner>=0.2.0"`

### Preserved unchanged

- `layout_math.py` — pure Python, no LaTeX deps
- `models.py` — data models
- `cli.py` — CLI entry points
- `data_loader.py` — data loading
- `text.py` — `strip_5etools_tags()` stays, `escape_latex()` becomes dead code
- `feat_utils.py` — formatting helpers

### Files to delete (after validation)

- `src/ttrpg_cards/latex/` entire directory
- `src/ttrpg_cards/latex/validator.py` (ChkTeX)
- `scripts/calibrate_chars_per_line.py` (LaTeX-specific; replace with
  weasyprint version if needed)

## Blank Card Handling

Last page may have < 8 slots. Fill remaining positions with blank cards
(parchment background, no border, no content):

```python
def _blank_card_html(size: CardSize) -> str:
    card_w = 63.5 if size == CardSize.MTG else 76.2
    card_h = 88.9 if size == CardSize.MTG else 127.0
    return (
        f'<div class="card" style="background:#F2EBD9; '
        f'width:{card_w}mm; height:{card_h}mm; '
        f'border:none; border-radius:2mm;"></div>'
    )
```

## Text Escaping Flow

```
Raw 5etools entry text
  → strip_5etools_tags()  (remove {@...} markup, keep display text)
  → stored in TextEntry.text / ListEntry.items
  → passed through yattag text()  (auto-escapes &, <, >)
  → weasyprint HTML → PDF
```

No `escape_latex()` call anywhere. The only pre-escape step is removing 5etools
tags.

## Full-bleed Rules

In CSS, section rules extend past the card-inner padding using negative margins:

```css
.section-rule {
  margin-left: -1.5mm;
  margin-right: -1.5mm;
  width: calc(100% + 3mm);
  border: none;
  border-top: 1pt solid #C03E2E;
}
```

Same approach for the stat table `<table>` and footer `<hr>`. The outer card
div clips everything via `overflow: hidden`.

## Migration Order

| Step | What | Est. time |
|------|------|-----------|
| 1 | `uv add weasyprint yattag` | 1 min |
| 2 | Create `styles.py` — CSS strings, color maps, dimensions | 20 min |
| 3 | Create `card_html.py` — render_card(), stat table, all sections | 90 min |
| 4 | Create `page_html.py` — render_document(), page grid, blanks | 30 min |
| 5 | Create `render_pdf.py` — weasyprint wrapper | 5 min |
| 6 | Create `__init__.py` — public exports | 2 min |
| 7 | Update `generator.py` — swap renderer, change text escaping | 15 min |
| 8 | Generate test output, verify card dimensions and text fit | 20 min |
| 9 | Recalibrate `_CHARS_PER_LINE` if Pango wraps differently than LaTeX | 30 min |
| 10 | Cleanup: remove `latex/`, `pylatex`, `rvid-tex-runner` | 10 min |

## Known Risks

1. **Chars-per-line mismatch**: Pango may wrap text differently than LaTeX
   (estimated ±2 chars/line, ~5% difference). If font size selection produces
   visible overflow/underflow, rebuild `_CHARS_PER_LINE` via a weasyprint
   calibration script.
2. **weasyprint border-radius + overflow**: Some weasyprint versions clip
   content to rounded corners inconsistently. Test with a sample card first.
   Workaround: apply `overflow: hidden` to the outer div, or adjust border
   radius to avoid content touching corners.
3. **Font name resolution**: If `font-family: 'OpenDyslexic'` doesn't resolve
   via fontconfig, fall back to `@font-face` with explicit path to the `.otf`
   file at `/usr/share/fonts/opentype/opendyslexic/OpenDyslexic-Regular.otf`.
