"""Add split_after for overflowed cards at 7pt.

Splits at the first paragraph boundary.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from ttrpg_cards.data_loader import filter_spells, load_spells
from ttrpg_cards.generator import _spell_to_model
from ttrpg_cards.models import ListEntry, TextEntry


def first_para_text(entries) -> str | None:
    if not entries:
        return None
    first = entries[0]
    if isinstance(first, TextEntry):
        text = first.text
        for sep in (". ", ".\n"):
            if sep in text:
                idx = text.index(sep) + 1
                return text[:idx].strip()
        return text.rstrip(".!?").strip() + "."
    if isinstance(first, ListEntry) and first.items:
        return first.items[0]
    return None


def _needs_quoting(name) -> bool:
    return any(c in name for c in " .'\"/")


def _variants(source, name) -> list[str]:
    q = f'"{name}"'
    v = [f"[cards.spells.mtg.{source}.{q}]"]
    if not _needs_quoting(name):
        v.append(f"[cards.spells.mtg.{source}.{name}]")
    return v


def main() -> None:
    raw = load_spells()
    filtered = filter_spells(raw)
    filtered.sort(key=lambda s: (s.get("level", 0), s.get("name", "")))
    models = {(m.source, m.name): m for m in (_spell_to_model(s) for s in filtered)}

    path = Path("ttrpg-cards.toml")
    content = path.read_text()
    lines = content.split("\n")

    overflow = Path("overflow_7.txt").read_text()

    cards = []
    current = None
    for line in overflow.split("\n"):
        m = re.match(r"^\s{2}(\S.*)$", line)
        if m and not line.strip().startswith("footer:") and not line.strip().startswith("entries:"):
            current = m.group(1).strip()
        elif line.strip().startswith("footer:") and current:
            footer = line.split("footer:", 1)[1].strip()
            src = re.search(r"\(([A-Za-z0-9/-]+)\)", footer)
            if src:
                source = src.group(1)
                base = re.sub(r"\s*\[\d+/\d+\]\s*$", "", current).strip()
                is_cont = re.search(r"\[(\d+)/\d+\]$", current.strip())
                part = int(is_cont.group(1)) if is_cont else 1
                cards.append((source, base, part))
            current = None

    updates = 0
    for source, name, part in cards:
        model = models.get((source, name))
        if not model:
            continue
        text = first_para_text(model.entries)
        if not text:
            continue

        variants = _variants(source, name)
        fidx = None
        for i, line in enumerate(lines):
            if line.strip() in variants:
                fidx = i
                break
        if fidx is None:
            continue

        if part == 1:
            split_idx = None
            for j in range(fidx + 1, min(fidx + 10, len(lines))):
                stripped = lines[j].strip()
                if stripped.startswith("split_after"):
                    split_idx = j
                    break
                if stripped.startswith("[") and stripped.startswith("[cards."):
                    break

            if split_idx is not None:
                lines[split_idx] = f"split_after = [{json.dumps(text)}]"
            else:
                ip = fidx + 1
                while ip < len(lines) and lines[ip].strip() != "":
                    if lines[ip].strip().startswith("[") and lines[ip].strip().startswith(
                        "[cards."
                    ):
                        break
                    ip += 1
                lines.insert(ip, f"split_after = [{json.dumps(text)}]")
            updates += 1

        elif part == 2:
            # Find and extend split_after array
            for j in range(fidx + 1, min(fidx + 10, len(lines))):
                if lines[j].strip().startswith("split_after"):
                    line = lines[j]
                    items = re.findall(r'"([^"]*)"', line)
                    items.append(text)
                    lines[j] = f"split_after = {json.dumps(items)}"
                    updates += 1
                    break

    content = "\n".join(lines) + "\n"
    path.write_text(content)
    print(f"Updated {updates} cards with split_after")


if __name__ == "__main__":
    main()
