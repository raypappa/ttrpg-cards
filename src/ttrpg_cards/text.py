"""LaTeX escaping and 5etools tag stripping."""

from __future__ import annotations

import re

# ── LaTeX escaping / 5etools tag stripping ────────────────────────────────────


def strip_5etools_tags(text: str) -> str:
    """Remove 5etools {@tag content} markup from raw text, keeping display text.

    Works by repeatedly stripping innermost (non-nested) {@...} tags,
    extracting the last pipe-delimited segment as the display value.
    Runs on raw text BEFORE LaTeX escaping.
    """
    pattern = re.compile(r"\{@[^{}]*\}")

    def _extract(m: re.Match) -> str:  # type: ignore[type-arg]
        inner = m.group(0)[1:-1]  # strip outer { }
        parts = inner.split("|")
        first = parts[0]
        if first.startswith("@filter"):
            return first.split(None, 1)[-1].strip()
        return parts[-1].strip() if len(parts) > 1 else first.split(None, 1)[-1].strip()

    prev = None
    while prev != text:
        prev = text
        text = pattern.sub(_extract, text)

    return text
