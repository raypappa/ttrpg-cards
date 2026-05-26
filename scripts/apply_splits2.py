"""Append second split_after entries for [2/2] cards that still overflow.

Reads split_points_final.txt and appends each split point to the
existing split_after array in ttrpg-cards.toml, handling multi-line arrays.
"""

from __future__ import annotations

import re
from pathlib import Path


def _find_array_end(lines: list[str], start: int) -> int:
    """Find the end line index of a multi-line TOML array starting at start."""
    for i in range(start, len(lines)):
        stripped = lines[i].strip()
        if stripped.endswith("]"):
            return i
    return start


def _collect_array_items(lines: list[str], start: int, end: int) -> list[str]:
    """Extract string items from a TOML array (possibly multi-line)."""
    raw = " ".join(lines[j].strip() for j in range(start, end + 1))
    m = re.match(r"split_after = \[(.*)\]", raw)
    if not m:
        return []
    inner = m.group(1)
    return re.findall(r'"((?:[^"\\]|\\.)*)"', inner)


def _format_array(items: list[str]) -> str:
    """Format a list of strings as a TOML array, multi-line for long values."""
    if not items:
        return "split_after = []"
    if all(len(i) < 60 for i in items):
        inner = ", ".join(f'"{i}"' for i in items)
        if len(inner) < 100:
            return f"split_after = [{inner}]"
    lines = ["split_after = ["]
    lines.extend(f'  "{item}",' for item in items)
    lines.append("]")
    return "\n".join(lines)


def main() -> None:
    split_text = Path("split_points_final.txt").read_text()
    config_path = Path("ttrpg-cards.toml")
    content = config_path.read_text()
    lines = content.split("\n")

    entries: list[tuple[str, str]] = []
    for m in re.finditer(
        r'^\s+\[cards\.spells\.mtg\.(.+?)\]$\s+split_after = \[(?:null|"((?:[^"\\]|\\.)*)")\]',
        split_text,
        re.MULTILINE,
    ):
        val = m.group(2)
        if val:
            entries.append((m.group(1), val))

    print(f"Found {len(entries)} non-null split points")

    updates = 0
    skipped = 0
    not_found = 0

    for path_str, split_val in entries:
        hdr = f"[cards.spells.mtg.{path_str}]"
        hdr_idx = None
        for i, line in enumerate(lines):
            if line.strip() == hdr:
                hdr_idx = i
                break

        if hdr_idx is None:
            print(f"  Header not found: {hdr}")
            not_found += 1
            continue

        arr_start = None
        for j in range(hdr_idx + 1, min(hdr_idx + 30, len(lines))):
            if lines[j].strip().startswith("split_after"):
                arr_start = j
                break

        if arr_start is None:
            print(f"  No split_after: {path_str}")
            not_found += 1
            continue

        arr_end = _find_array_end(lines, arr_start)
        current_items = _collect_array_items(lines, arr_start, arr_end)

        if split_val in current_items:
            skipped += 1
            continue

        current_items.append(split_val)
        new_block = _format_array(current_items)
        new_lines = new_block.split("\n")

        # Replace old array lines with new block
        old_count = arr_end - arr_start + 1
        new_count = len(new_lines)

        if new_count == old_count:
            for k in range(new_count):
                lines[arr_start + k] = new_lines[k]
        elif new_count < old_count:
            for k in range(new_count):
                lines[arr_start + k] = new_lines[k]
            for k in range(new_count, old_count):
                lines[arr_start + k] = ""
        else:
            # Need to insert more lines
            for k in range(old_count):
                lines[arr_start + k] = new_lines[k]
            for k in range(old_count, new_count):
                lines.insert(arr_start + k, new_lines[k])

        updates += 1

    content = "\n".join(lines) + "\n"
    config_path.write_text(content)
    print(f"Updated {updates} cards, {skipped} already present, {not_found} not found")


if __name__ == "__main__":
    main()
