from __future__ import annotations

# (font_pt, baselineskip_pt) — largest first
FONT_CANDIDATES: list[tuple[float, float]] = [
    (8.5, 9.5),
    (8.0, 9.0),
    (7.5, 8.5),
    (7.0, 8.0),
    (6.5, 7.5),
    (6.0, 7.0),
]

_FONT_TOLERANCE = 0.01


def baselineskip_for(font_pt: float) -> float:
    """Return the matching baselineskip for a given font size.

    Looks up the closest ``(font_pt, baselineskip_pt)`` pair from
    ``FONT_CANDIDATES``.  Falls back to ``font_pt + 1.0`` when no exact
    match exists (e.g. user-specified sizes).
    """
    for fp, lp in FONT_CANDIDATES:
        if abs(fp - font_pt) < _FONT_TOLERANCE:
            return lp
    return font_pt + 1.0
