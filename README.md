# TTRPG Cards

A CLI tool for generating TTRPG cards rendered as LaTeX — spells, magic items, monsters, class features, racial features, and feats. Cards are sized for Magic: The Gathering (63×88 mm) or 3×5 vertical layouts, optimized for letter-size paper printing.

All cards use the OpenDyslexic font for improved readability.

## Features

- **Multiple card types**: Spells, magic items, monsters, class features, racial features, feats
- **MTG & 3×5 sizes**: Choose between Magic: The Gathering dimensions or standard 3×5 card layout
- **LaTeX rendering**: Crisp, print-ready PDF output via `pdflatex`
- **OpenDyslexic font**: Accessible card design for improved readability
- **CLI-driven**: Full control via `click`-based command interface
- **5etools data**: Uses [5etools-mirror-3](https://github.com/5etools-mirror-3/5etools-2014-src) as the data source (git submodule)

## Prerequisites

### LaTeX

You need a LaTeX distribution with `pdflatex` installed:

**Debian/Ubuntu:**

```bash
sudo apt-get install -y texlive-latex-base texlive-fonts-recommended texlive-fonts-extra texlive-xetex latexmk fonts-freefont-otf
```

**macOS (Homebrew):**

```bash
brew install mactex
```

**Arch Linux:**

```bash
sudo pacman -S texlive-binextra texlive-latexextra texlive-fontsrecommended latexmk ttf-freefont
```

## Setup

```bash
# Clone the repository with submodules
git clone --recursive https://your-repo-url/ttrpg-cards.git
cd ttrpg-cards

# Install dependencies
uv sync
```

## Usage

```bash
# Generate all cards
uv run ttrpg-cards spells

# Generate cards for a specific type
uv run ttrpg-cards action
uv run ttrpg-cards bonus
uv run ttrpg-cards reaction
uv run ttrpg-cards minute
uv run ttrpg-cards hour

# Generate with custom size
uv run ttrpg-cards spells --size mtg
uv run ttrpg-cards spells --size 3x5

# Filter by source/level
uv run ttrpg-cards spells --source PHB --level 0
```

## Development

```bash
# Format code
ruff format .

# Type check
ty --python-version 3.13

# Run tests
pytest

# Run tests with coverage
pytest --cov=ttrpg_cards
```

## Project Structure

```
ttrpg-cards/
├── src/ttrpg_cards/         # Main package
├── cards/                   # Generated LaTeX card files
├── output/                  # Compiled PDF cards
├── data/5etools/            # 5etools data (git submodule)
├── pyproject.toml
└── README.md
```

## Card Sizes

| Size | Dimensions | Cards per page |
|------|-----------|----------------|
| MTG | 63.5 × 88.9 mm | 8 (4×2 grid) |
| 3×5 | 76.2 × 127 mm | 4 (2×2 grid) |

- All backgrounds should be hex #f2ebd9
- All text should be #000000

## Spell Card Layout

Borders and boundaries grid lines should be #3bafb1

Each spell card contains the following sections, top to bottom:

1. **Title** — Spell name in large text across the top
1. **Stats grid** (2×2 table):
   - Top-left: Casting Time
   - Top-right: Range
   - Bottom-left: Components (V, S, M)
   - Bottom-right: Duration
1. **Material component** — Italic description of the material component (M), shown below the stats grid
1. **Description** — Full spell text, including upcast ("At Higher Levels") rules where applicable
1. **Footer** — Class list, spell level, and school of magic (e.g. "Paladin (Conquest) — 1st level Abjuration")

Spells that exceed a single card's text capacity are split across multiple cards labeled `[1/2]`, `[2/2]`, etc.

## Feat Card Layout

Each feat card contains the following sections, top to bottom:

1. **Title** — Feat name, left-aligned at the top
2. **Prerequisite** — Shown below the title if one exists (e.g. "Prerequisite: Strength 13 or higher"); omitted if none
3. **Description** — Full feat text including any ability score improvement notes

Visual style:
- Card background: `#F2EBD9` (warm parchment) — only background color used
- Accent color: light purple (`#C9B8E8`) — applied to border, grid lines, and label text

## Racial Feature Card Layout

Each racial feature card contains the following sections, top to bottom:

1. **Title** — Feature name at the top
2. **Description** — Full feature text
3. **Footer** — Race name at the bottom (e.g. "Elf")

Visual style:
- Card background: `#F2EBD9` (warm parchment) — only background color used
- Accent color: light green (`#B8D9B8`) — applied to border, grid lines, and label text

## Class Feature Card Layout

Each class feature card contains the following sections, top to bottom:

1. **Title** — Feature name at the top
2. **Description** — Full feature text
3. **Footer** — Class, subclass (if applicable), and level at the bottom (e.g. "Fighter — Battle Master, Level 3")

Visual style:
- Card background: `#F2EBD9` (warm parchment) — only background color used
- Accent color: light blue (`#B8CDE8`) — applied to border, grid lines, and label text

## Data Source

Card data is pulled from [5etools-mirror-3](https://github.com/5etools-mirror-3/5etools-2014-src), a comprehensive D&D 5e rules data repository. It is included as a git submodule.

## Notes

While using the Magic: The Gathering card size, it will not use the backgrounds or color scheme's of them.

## License
