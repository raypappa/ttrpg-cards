# TTRPG Cards — Installation

## Prerequisites

You need LaTeX installed on your system. This project uses `pdflatex` via the `standalone` class.

### Install LaTeX

**Debian/Ubuntu:**
```bash
sudo apt-get update && sudo apt-get install -y texlive-latex-base texlive-fonts-recommended texlive-fonts-extra texlive-latex-extra texlive-xetex texlive-lang-english latexmk fonts-freefont-otf
```

**Fedora/RHEL:**
```bash
sudo dnf install texlive-latex-base texlive-fonts-recommended texlive-fonts-extra texlive-xetex latexmk freefont-ttf
```

**macOS (Homebrew):**
```bash
brew install mactex
```

**Arch Linux:**
```bash
sudo pacman -S texlive-binextra texlive-latexextra texlive-fontsrecommended texlive-fontsextra latexmk ttf-freefont
```

## Setup

1. Install LaTeX using one of the commands above.
2. Verify it works:
   ```bash
   pdflatex --version
   ```

## Usage

Generate all spell card `.tex` files:
```bash
```bash
uv run ttrpg-cards --help
```

This creates individual `.tex` files in subdirectories like `cards/spells_Players_Handbook_level0/`, etc.

Compile a single card:
```bash
cd cards/spells_Players_Handbook_level0
pdflatex spell_0001_Acid_Splash.tex
```

Compile all cards at once:
```bash
Output goes to `cards/` directory as individual .tex files.

## File Structure

```
ttrpg-cards/
├── src/ttrpg_cards/         # Main package
├── cards/                   # Generated .tex card files
├── INSTALL.md               # This file
├── data/5etools/            # 5etools data (git submodule)
├── pyproject.toml
└── README.md
```
