# TTRPG Cards — Agent Guide

## Project

CLI tool that generates D&D 5e spell cards as LaTeX files from [5etools](https://github.com/5etools-mirror-3/5etools-2014-src) JSON data, organized by casting time and card size (MTG 63.5×88.9mm or 3×5 inch). Cards use OpenDyslexic font and warm parchment styling.

## Commands

```bash
uv sync                                    # Install dependencies
uv run ttrpg-cards info                    # Show spell statistics
uv run ttrpg-cards spells --dry-run --source PHB --level 0 --size mtg  # Dry run
uv run ttrpg-cards spells --source PHB --size mtg -o cards             # Generate
uv run ttrpg-cards spells --source PHB --casting-time bonus -o cards   # Filter by casting time
ruff check .                             # Lint
ruff format .                            # Format
uv run ty check                              # Type check
pytest                                   # Tests (none written yet)
```

## Structure

```
src/ttrpg_cards/
  __init__.py          → exposes main()
  cli.py               → Click CLI (group + commands)
  models.py            → Pydantic models (Spell, CardSize, etc.)
  data_loader.py       → loads & filters 5etools JSON
  generator.py         → converts raw dicts → models, renders templates, writes .tex
  templates/__init__.py → Jinja2 env, filters, render_card(), render_page()
  templates/spells/spell_card_mtg.tex.jinja2 → MTG card layout (63.5×88.9mm)
  templates/spells/spell_card_3x5.tex.jinja2 → 3×5 card layout (76.2×127mm)
  templates/pages/cards_8_mtg.tex.jinja2 → 8-card page layout (MTG, 4×2 grid)
  templates/pages/cards_4_3x5.tex.jinja2 → 4-card page layout (3×5, 2×2 grid)
data/5etools/data/spells/  → git submodule, 5etools spell JSON files
cards/                        → generated .tex output
```

## Architecture

- **Data flow**: `load_spells()` → `filter_spells()` → `_spell_to_model()` → `render_card()` → write `.tex`
- **Grouping**: Output organized as `cards/spells_<Source>/<level>/spell_XXXX_<Name>.tex`
- **Templates**: Jinja2 with custom delimiters to avoid LaTeX `{}` conflicts:
  - Variables: `<<name>>`, `<<level>>`, `<<entries>>`
  - Blocks: `<% if ... %>` / `%>`
  - Comments: `## text ##`
- **Data source**: `data/5etools/data/spells/spells-*.json` files (525+ spells across 15 sources)
- **Font**: OpenDyslexic assumed at `/usr/share/fonts/truetype/opendyslexic/`

## Gotchas

1. **5etools data is wildly inconsistent** — the same field varies between files:
   - `components.m` can be `bool`, `str` (description), or `false`
   - `entries` can be plain strings OR `{'type': 'list', 'items': [...]}` (Druidcraft, Prestidigitation, Thaumaturgy)
   - `duration` has nested format `{"duration": {"type": "minute", "amount": 1}}` in some spells
   - `range.distance.amount` is optional (self-range spells only have `type: "self"`)
   - `_spell_to_model()` in `generator.py` needs to handle all these variants — don't assume clean schema

2. **Entries flattening** — `generator.py:256-262` handles `{'type': 'list', 'items': [...]}` by flattening into plain strings. Spells with nested list entries will NOT fail.

3. **Template search path**: `_templates_dir = os.path.dirname(__file__)` resolves to `src/ttrpg_cards/templates/` — the templates directory IS the search path root.

4. **Duration has multiple formats** — `generator.py:202-233` handles three variants: standard `{"type": "timed", "value": X, "unit": Y}`, nested `{"duration": {"type": "minute", "amount": 1}}`, and string-based `"duration": "concentration, up to 10 min"`.

5. **`typing.List` and `typing.Optional` deprecation** — code uses them extensively but `from __future__ import annotations` makes them safe at runtime. Migrate to `list` / `| None` gradually.

6. **Type checker noise** — basedpyright reports `reportMissingTypeArgument` on bare `dict`/`Pattern` types and `reportUnknownMemberType` on dynamic 5etools data. These are expected; the data is inherently untyped. Don't waste time fixing type warnings on raw data processing.

7. **Casting times extend beyond action**: Found `minute` (61 spells) and `hour` (19 spells) in addition to the standard action/bonus/reaction.

8. **Source abbreviations** use a mapping in `data_loader.py:11-28` and duplicated in `templates/__init__.py:138-144`. Keep in sync.

9. **CLI is flat** — only `info` and `spells` commands exist. No casting time shortcut subcommands. Use `--casting-time` filter on the `spells` command.

## Code Patterns

- All modules use `from __future__ import annotations`
- Pydantic `BaseModel` for all structured data
- Click CLI uses `@click.pass_context` with `ctx.obj["data_dir"]` for shared state
- Error handling: `filter_spells()` returns empty list, not exceptions
- Generator uses `os.makedirs(exist_ok=True)` — safe to re-run

## What Not to Do

- Don't modify files under `data/5etools/` — it's a git submodule with external data
- Don't hardcode source abbreviations or casting times — use the UNIFIED_TEMPLATE dict and source_name mapping
- Don't commit to remote — no push policy
