# TTRPG Cards — Agent Guide

## Project

CLI tool that generates D&D 5e cards (spells, feats, class features, racial features) as PDF via yattag HTML + weasyprint. Data from [5etools](https://github.com/5etools-mirror-3/5etools-2014-src) JSON. Uses OpenDyslexicMono monospace font and warm parchment styling.

## Commands

```bash
uv sync                              # Install dependencies
uv run ttrpg-cards spells            # Generate spell cards (all sources by default)
uv run ttrpg-cards spells --source PHB --class Wizard   # Filter by source + class
uv run ttrpg-cards spells --skip-overflow               # Drop spells that overflow one card
uv run ttrpg-cards feats --source PHB                   # Feat cards
uv run ttrpg-cards class-features --class Fighter             # Class feature cards
uv run ttrpg-cards racial-features --race Elf           # Racial feature cards
uv run ttrpg-cards feats --dry-run                      # Dry run (count + estimate)
uv run ttrpg-cards info                                 # Data source statistics
ruff check .                         # Lint
ruff format .                        # Format
uv run ty                            # Type check
pytest                               # Tests (none written yet)
pytest --cov=ttrpg_cards             # Coverage
```

## Structure

```
src/ttrpg_cards/
  __init__.py          → exposes main() from cli.py
  cli.py               → Click CLI: spells | feats | class-features | racial-features | info
  models.py            → Pydantic models (Spell, Feat, ClassFeature, RacialFeature, CardSlot, etc.)
  data_loader.py       → loads & filters 5etools JSON (spells, feats, class features, racial features)
  generator.py         → dict → model → CardSlot → render → PDF
  feat_utils.py        → format_prerequisite(), format_ability(), flatten_feat_entries(), SOURCE_NAMES
  text.py              → LaTeX escaping (legacy), strip_5etools_tags(), effective_char_count()
  renderer/
    __init__.py        → exports render_card, render_document, write_pdf
    card_html.py       → CardSlot → HTML card <div> via yattag
    page_html.py       → list[CardSlot] → full HTML doc with @page rules + grid
    render_pdf.py      → HTML string → PDF via weasyprint
    styles.py          → CSS templates, color maps, dimension tables, grid positions
    layout.py          → pick_font_size(), entries_fit(), split logic helpers
data/5etools/          → git submodule, 5etools JSON data
cards/                 → generated PDF output directory
```

## Key Architecture

- **Data flow**: JSON dict → model → CardSlot → HTML → single PDF file
- **Output**: Single PDF per invocation (e.g. `cards/spells_phb.pdf`), not individual .tex files
- **Card splitting**: Long text auto-splits across continuation cards labeled `[1/N], [2/N]...`
- **Font sizing**: `pick_font_size()` picks largest from 6 candidates (8.5–6.0pt) that fits; all continuation cards share same size
- **5etools data is inconsistent** — `components.m` can be `bool`, `str`, or `false`; `entries` can be strings or `{type: "list", items: [...]}`; `duration` has nested/special formats. See `generator.py:_spell_to_model()` for all the variants.
- **Class index** loaded from `sources.json` (not embedded in spell files). Attached as `_classes` key.

## Card Colors (defined in `renderer/styles.py`)

| Card type      | Border/Accent |
|----------------|---------------|
| Spell          | `#C03E2E`     |
| Feat           | `#8E44AD`     |
| Class feature  | `#8E44AD`     |
| Racial feature | `#8E44AD`     |

All backgrounds `#F2EBD9` (warm parchment). Text `#000000`.

## Dependencies & Conventions

- Python ≥3.13, `uv` for package management, `click` CLI, `pydantic` models, `yattag` HTML builder, `weasyprint` PDF
- `from __future__ import annotations` in all modules
- Pydantic `BaseModel` for data models; `@dataclass` for `CardSlot`, `TextEntry`, `ListEntry`
- `ty` is the type checker (not `mypy` or `basedpyright`); run `uv run ty`
- `ruff` for lint + format (no `pyproject.toml` config file — TOML is tool-agnostic; pyproject.toml only has `[project]` and `[dependency-groups]`)
- No test suite exists yet (`pytest` configured but zero tests written)

## Gotchas

- **`components.m` can be `false` (bool)** — generator checks string truthiness, not just `bool()`. `m_val if m_val != "false" else False`
- **Feat entries are deeply nested** — `flatten_feat_entries()` in `feat_utils.py` recurses into list/section/entries/item/table blocks
- **Feat prerequisites have 10+ formats** — `format_prerequisite()` handles `other`, `level`, `race`, `ability`, `proficiency`, `spellcasting`, `campaign`, `feat`, `background`
- **Font is OpenDyslexicMono** (monospace) at `/usr/share/fonts/opentype/opendyslexic/OpenDyslexicMono-Regular.otf`. Different from the old OpenDyslexic (non-mono). Glyph metrics matter for `effective_char_count()` and `chars_per_line()`.
- **Data files under `data/5etools/` are a git submodule** — don't modify them
- **`ty` type checker reports `reportMissingTypeArgument` / `reportUnknownMemberType` on raw 5etools data** — expected noise, ignore
- **`--dry-run` is available** on spells, feats, class-features, and racial-features commands — prints count + page estimate
- **`.gitignore` ignores `*.tex` and `*.pdf`** — generated artifacts never committed
- **`:refSubclassFeature` entries in feat data** — `flatten_feat_entries()` converts these to `[Name]` placeholder text

## What Not to Do

- Don't modify anything under `data/5etools/` (git submodule)
- Don't hardcode source abbreviations — use `SOURCE_NAMES` dict in `feat_utils.py` (keep in sync with `data_loader._source_name`)
- Don't add Jinja2 templates — the renderer is yattag HTML + weasyprint
- Don't introduce LaTeX dependencies — the project migrated from LaTeX to HTML/CSS
- Don't commit generated files (PDFs, .tex, .aux)
