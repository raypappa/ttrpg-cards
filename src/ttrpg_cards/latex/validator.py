"""LaTeX structural validation via ChkTeX."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from dataclasses import dataclass

# ChkTeX rules suppressed for generated output (all are false positives):
#   1  – "Command terminated with space": pylatex trailing-% line comments
#   6  – "`]' expected, found `}'": pylatex encodes [ ] as {[} {]} inside braces
#   7  – "`}' expected, found `]'": same as above
#   8  – "Wrong length of dash" (user-regex variant)
#   9  – Bracket mismatch (same root cause as 6/7)
#   26 – "Use \toprule/\midrule/\bottomrule": card tables intentionally use \hline
#   28 – Duplicate of rule 1 in some chktex versions
#   44 – "Wrong length of dash": numeric ranges in unprocessed 5etools tags
_MUTED_RULES: tuple[int, ...] = (1, 6, 7, 8, 9, 26, 28, 44)

_chktex_available_cache: list[bool] = []


def _chktex_available() -> bool:
    if not _chktex_available_cache:
        _chktex_available_cache.append(shutil.which("chktex") is not None)
    return _chktex_available_cache[0]


@dataclass
class TexProblem:
    file: str
    line: int
    col: int
    rule: str
    message: str
    context: str


# Real newline as record separator — subprocess doesn't expand \n in strings.
_CHKTEX_FORMAT = "%f:%l:%c:%n:%m\n"
_LINE_RE = re.compile(r"^(.+?):(\d+):(\d+):(\d+):(.+)$")


def validate_tex(tex_path: str) -> list[TexProblem]:
    """Run ChkTeX on *tex_path* and return a list of problems.

    Returns an empty list if ChkTeX is not installed or if no problems are
    found.  Never raises — validation is best-effort.
    """
    if not _chktex_available():
        return []

    mute_flags = [f"-n{r}" for r in _MUTED_RULES]

    try:
        result = subprocess.run(
            [
                "chktex",
                "-q",
                "-f",
                _CHKTEX_FORMAT,
                *mute_flags,
                os.path.abspath(tex_path),
            ],
            capture_output=True,
            text=True,
        )
        problems: list[TexProblem] = []
        for raw_line in result.stdout.splitlines():
            m = _LINE_RE.match(raw_line)
            if not m:
                continue
            fname, line, col, rule_num, msg = m.groups()
            problems.append(
                TexProblem(
                    file=fname,
                    line=int(line),
                    col=int(col),
                    rule=f"Warning {rule_num}",
                    message=msg,
                    context="",
                )
            )
        return problems
    except Exception:  # noqa: BLE001
        return []


def print_validation(tex_path: str, problems: list[TexProblem]) -> None:
    """Print validation results to stdout in a compact format."""
    if not problems:
        return
    print(f"  ChkTeX: {len(problems)} warning(s) in {os.path.basename(tex_path)}")
    for p in problems:
        loc = f"{os.path.basename(p.file)}:{p.line}:{p.col}"
        print(f"    [{p.rule}] {loc} — {p.message}")
