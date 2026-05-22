"""LaTeX escaping, 5etools tag stripping, and font-metric helpers."""

from __future__ import annotations

import functools
import os

from fontTools.ttLib import TTFont


# ── LaTeX escaping / 5etools tag stripping ────────────────────────────────────


def escape_latex(text: str) -> str:
    """Escape LaTeX special characters."""
    replacements = {
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
        "{": r"\{",
        "}": r"\}",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
        "\\": r"\textbackslash{}",
    }
    for bad, good in replacements.items():
        text = text.replace(bad, good)
    return text


def strip_5etools_tags(text: str) -> str:
    """Remove 5etools {@tag content} markup from raw text, keeping display text.

    Works by repeatedly stripping innermost (non-nested) {@...} tags,
    extracting the last pipe-delimited segment as the display value.
    Runs on raw text BEFORE LaTeX escaping.
    """
    import re

    pattern = re.compile(r"\{@[^{}]*\}")

    def _extract(m: re.Match) -> str:  # type: ignore[type-arg]
        inner = m.group(0)[1:-1]  # strip outer { }
        parts = inner.split("|")
        first = parts[0]
        if first.startswith("@filter"):
            return first.split(None, 1)[-1].strip()
        display = (
            parts[-1].strip() if len(parts) > 1 else first.split(None, 1)[-1].strip()
        )
        return display

    prev = None
    while prev != text:
        prev = text
        text = pattern.sub(_extract, text)

    return text


# ── Font metrics for width-based entry splitting ─────────────────────────────

_FONT_DIR = os.path.expanduser("/usr/share/fonts/opentype/opendyslexic")
_FONT_PATH = os.path.join(_FONT_DIR, "OpenDyslexic-Regular.otf")


@functools.lru_cache(maxsize=1)
def _get_glyph_advances() -> dict[str, float]:
    """Load glyph advance widths in ems from the OpenDyslexic font."""
    font = TTFont(_FONT_PATH)
    cmap = font.getBestCmap()
    upem = font["head"].unitsPerEm  # type: ignore[attr-defined]  # ty: ignore[unresolved-attribute]
    hmtx = font["hmtx"]  # type: ignore[index]
    advances: dict[str, float] = {}
    for char_code, glyph_name in cmap.items():  # type: ignore[union-attr]  # ty: ignore[unresolved-attribute]
        advances[chr(char_code)] = hmtx[glyph_name][0] / upem
    if " " not in advances:
        advances[" "] = 0.3
    return advances


@functools.lru_cache(maxsize=1)
def _font_avg_advance() -> float:
    """Average glyph advance weighted by actual spell-text character frequency."""
    # Across 344,829 characters from all PHB spells, the mean width is 0.5373em
    return 0.5373


def _un_escape_latex(text: str) -> str:
    """Reverse escape_latex to get plain text for width measurement."""
    for esc, char in [
        (r"\textasciitilde{}", "~"),
        (r"\textasciicircum{}", "^"),
        (r"\textbackslash{}", "\\"),
        (r"\&", "&"),
        (r"\%", "%"),
        (r"\$", "$"),
        (r"\#", "#"),
        (r"\_", "_"),
        (r"\{", "{"),
        (r"\}", "}"),
    ]:
        text = text.replace(esc, char)
    return text


def effective_char_count(text: str) -> float:
    """Return character count adjusted for glyph widths.

    Measures total rendered glyph width relative to the font's average,
    so wide characters (W, M) contribute more than narrow ones (i, l).
    """
    plain = _un_escape_latex(text)
    if not plain:
        return 0.0
    glyphs = _get_glyph_advances()
    total = sum(glyphs.get(ch, 0.5) for ch in plain)
    return total / _font_avg_advance()
