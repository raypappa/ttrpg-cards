#!/usr/bin/env python3
"""Measure actual chars-per-line for each (font_pt, card_size) by compiling LaTeX.

Typesets a known paragraph of representative spell text inside a savebox
matching each card's text width, measures the box height, and divides by
baselineskip to get actual line count.

Usage:
    uv run python scripts/calibrate_chars_per_line.py

Prints a Python dict literal ready to paste into layout_math.py.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile

# ── Card geometry (must match layout_math.py) ────────────────────────────────

MM_TO_PT = 2.8346

CARD_CONFIGS = {
    "MTG": {
        "width_mm": 63.5,
        "pad_lr_mm": 1.5 * 2,
        "boxrule_pt": 1.5 * 2,
    },
    "THREE_BY_FIVE": {
        "width_mm": 76.2,
        "pad_lr_mm": 2.0 * 2,
        "boxrule_pt": 2.0 * 2,
    },
}

FONT_CANDIDATES: list[tuple[float, float]] = [
    (8.0, 9.0),
    (7.5, 8.5),
    (7.0, 8.0),
    (6.5, 7.5),
    (6.0, 7.0),
    (5.5, 6.5),
    (5.0, 6.0),
]

FONT_DIR = "/usr/share/fonts/opentype/opendyslexic"

# Representative spell text — mixed case, spaces, punctuation.
# Long enough to wrap many times at every font size. Single paragraph.
SAMPLE_TEXT = (
    "You create a momentary circle of spectral blades that sweep around you. "
    "Each creature within range, other than you, must succeed on a Dexterity "
    "saving throw or take 6d10 slashing damage. On a failed save the target is "
    "also blinded until the end of your next turn. A creature that is "
    "incapacitated automatically fails this saving throw. The blades ignore "
    "cover and cannot be blocked by shield or armor. This spell has no effect "
    "on constructs or undead creatures of any kind whatsoever."
)

SAMPLE_CHAR_COUNT = len(SAMPLE_TEXT)


def text_width_pt(cfg: dict) -> float:  # type: ignore[type-arg]
    return cfg["width_mm"] * MM_TO_PT - cfg["pad_lr_mm"] * MM_TO_PT - cfg["boxrule_pt"]


def build_tex(cfg: dict, font_pt: float, line_pt: float) -> str:  # type: ignore[type-arg]
    tw_pt = text_width_pt(cfg)
    # Escape backslash in sample text (none expected, but be safe)
    sample = SAMPLE_TEXT.replace("\\", r"\textbackslash{}")
    # We measure \ht+\dp of the paragraph box, plus a single-line reference box
    # to derive: n_lines = (para_total - single_total) / line_pt + 1
    single = "X"
    return (
        r"\documentclass{article}" + "\n"
        r"\usepackage{fontspec}" + "\n"
        r"\setmainfont{OpenDyslexic}[" + "\n"
        f"  Path={FONT_DIR}/,\n"
        r"  Extension=.otf," + "\n"
        r"  UprightFont=*-Regular" + "\n"
        r"]" + "\n"
        r"\newwrite\calibout" + "\n"
        r"\immediate\openout\calibout=\jobname.calibdata" + "\n"
        r"\newlength{\paraht}\newlength{\singleht}" + "\n"
        r"\newsavebox{\parabox}\newsavebox{\singlebox}" + "\n"
        r"\begin{document}" + "\n"
        r"\pagestyle{empty}" + "\n"
        r"\setlength{\parindent}{0pt}" + "\n"
        rf"\savebox{{\singlebox}}{{\begin{{minipage}}{{{tw_pt:.4f}pt}}"
        rf"\fontsize{{{font_pt}pt}}{{{line_pt}pt}}\selectfont {single}\end{{minipage}}}}"
        + "\n"
        r"\setlength{\singleht}{\dimexpr\ht\singlebox+\dp\singlebox\relax}" + "\n"
        rf"\savebox{{\parabox}}{{\begin{{minipage}}{{{tw_pt:.4f}pt}}"
        rf"\fontsize{{{font_pt}pt}}{{{line_pt}pt}}\selectfont " + sample + "\n"
        r"\end{minipage}}" + "\n"
        r"\setlength{\paraht}{\dimexpr\ht\parabox+\dp\parabox\relax}" + "\n"
        r"\immediate\write\calibout{para={\the\paraht},single={\the\singleht}}" + "\n"
        r"\end{document}" + "\n"
    )


def compile_and_read(
    cfg: dict,  # type: ignore[type-arg]
    font_pt: float,
    line_pt: float,
    jobname: str,
    workdir: str,
) -> tuple[float, float] | None:
    tex = build_tex(cfg, font_pt, line_pt)
    tex_path = os.path.join(workdir, f"{jobname}.tex")
    data_path = os.path.join(workdir, f"{jobname}.calibdata")

    with open(tex_path, "w") as f:
        f.write(tex)

    result = subprocess.run(
        ["xelatex", "-interaction=nonstopmode", f"-jobname={jobname}", tex_path],
        cwd=workdir,
        capture_output=True,
        text=True,
    )

    if result.returncode != 0:
        print(f"  ERROR compiling {jobname}:", file=sys.stderr)
        print(result.stdout[-1000:], file=sys.stderr)
        return None

    if not os.path.exists(data_path):
        print(f"  ERROR: {data_path} not written", file=sys.stderr)
        return None

    with open(data_path) as f:
        content = f.read()

    m = re.search(r"para=\{([\d.]+)pt\},single=\{([\d.]+)pt\}", content)
    if not m:
        print(f"  ERROR: could not parse calibdata: {content!r}", file=sys.stderr)
        return None

    para_ht = float(m.group(1))
    single_ht = float(m.group(2))
    return para_ht, single_ht


def main() -> None:
    results: dict[str, dict[float, float]] = {}

    with tempfile.TemporaryDirectory(prefix="ttrpg_calib_") as workdir:
        for size_name, cfg in CARD_CONFIGS.items():
            results[size_name] = {}
            tw = text_width_pt(cfg)
            print(
                f"\n{size_name} (text_width={tw:.2f}pt, sample={SAMPLE_CHAR_COUNT} chars)"
            )
            for font_pt, line_pt in FONT_CANDIDATES:
                jobname = f"calib_{size_name}_{font_pt}".replace(".", "_")
                result = compile_and_read(cfg, font_pt, line_pt, jobname, workdir)
                if result is None:
                    print(f"  {font_pt}pt: FAILED")
                    continue
                para_ht, single_ht = result
                # n_lines = (para_total - single_total) / line_pt + 1
                n_lines = (para_ht - single_ht) / line_pt + 1
                cpl = SAMPLE_CHAR_COUNT / n_lines
                results[size_name][font_pt] = cpl
                print(
                    f"  {font_pt}pt/{line_pt}pt bls: para={para_ht:.2f}pt, single={single_ht:.2f}pt → {n_lines:.1f} lines → {cpl:.2f} chars/line"
                )

    # Print lookup table ready to paste
    print(
        "\n\n# ── Measured chars-per-line lookup table ────────────────────────────────────"
    )
    print("# Generated by scripts/calibrate_chars_per_line.py")
    print(
        "# Key: (CardSize, font_pt) -> chars per line (OpenDyslexic-Regular, measured)"
    )
    print("_CHARS_PER_LINE: dict[tuple[CardSize, float], float] = {")
    size_map = {"MTG": "CardSize.MTG", "THREE_BY_FIVE": "CardSize.THREE_BY_FIVE"}
    for size_name, data in results.items():
        for font_pt in sorted(data.keys(), reverse=True):
            cpl = data[font_pt]
            print(f"    ({size_map[size_name]}, {font_pt}): {cpl:.1f},")
    print("}")


if __name__ == "__main__":
    main()
