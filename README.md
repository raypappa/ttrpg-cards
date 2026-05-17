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

| Size | Dimensions | Description |
|------|-----------|-------------|
| MTG | 63 × 88 mm | Standard Magic: The Gathering card size |
| 3×5 | 3 × 5 in | Vertical 3×5 inch card layout |

## Data Source

Card data is pulled from [5etools-mirror-3](https://github.com/5etools-mirror-3/5etools-2014-src), a comprehensive D&D 5e rules data repository. It is included as a git submodule.

## Notes

While using the Magic: The Gathering card size, it will not use the backgrounds or color scheme's of them.

## License
