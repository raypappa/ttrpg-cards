"""Update ttrpg-cards.toml with font_size for overflowed cards."""

from __future__ import annotations

import re
import sys
from pathlib import Path


def parse_overflow_file(path: str) -> set:
    text = Path(path).read_text()
    cards = set()
    current_name = None
    for line in text.split("\n"):
        m = re.match(r"^\s{2}(\S.*)$", line)
        if m and not line.strip().startswith("footer:") and not line.strip().startswith("entries:"):
            current_name = m.group(1).strip()
        elif line.strip().startswith("footer:") and current_name:
            footer = line.split("footer:", 1)[1].strip()
            src_m = re.search(r"\(([A-Za-z0-9/-]+)\)", footer)
            if src_m:
                source = src_m.group(1)
                base_name = re.sub(r"\s*\[\d+/\d+\]\s*$", "", current_name).strip()
                cards.add((source, base_name))
    return cards


def _needs_quoting(name: str) -> bool:
    return any(c in name for c in " .'/")


def _header_variants(source: str, name: str) -> list[str]:
    """Generate possible header forms for a card."""
    bare = name
    quoted = f'"{name}"'
    variants = [f"[cards.spells.mtg.{source}.{quoted}]"]
    if not _needs_quoting(name):
        variants.append(f"[cards.spells.mtg.{source}.{bare}]")
    return variants


def _make_header(source: str, name: str) -> str:
    """Create the canonical header, matching existing style (unquoted if simple)."""
    if _needs_quoting(name):
        return f'[cards.spells.mtg.{source}."{name}"]'
    return f"[cards.spells.mtg.{source}.{name}]"


def update_toml(
    overflow_cards: set[tuple[str, str]],
    set_to: float,
    config_path: str = "ttrpg-cards.toml",
) -> int:
    path = Path(config_path)
    content = path.read_text()
    lines = content.split("\n")

    updates = 0
    new_sections = 0

    for source, name in sorted(overflow_cards):
        variants = _header_variants(source, name)
        canonical_header = _make_header(source, name)

        # Check if section exists (any variant)
        found_idx = None
        found_header = None
        for i, line in enumerate(lines):
            stripped = line.strip()
            if stripped in variants:
                found_idx = i
                found_header = stripped
                break

        if found_idx is not None:
            # Normalize to canonical form
            if found_header != canonical_header:
                lines[found_idx] = canonical_header

            # Look for font_size
            for j in range(found_idx + 1, min(found_idx + 10, len(lines))):
                stripped = lines[j].strip()
                if stripped.startswith("font_size"):
                    current_val = float(stripped.split("=", 1)[1].strip())
                    if current_val > set_to:
                        lines[j] = f"font_size = {set_to}"
                        updates += 1
                    break
                if stripped.startswith("[") and stripped.startswith("[cards."):
                    lines.insert(j, f"font_size = {set_to}")
                    updates += 1
                    break
            else:
                # End of scan without finding font_size or next section
                insert_pos = found_idx + 1
                while insert_pos < len(lines) and lines[insert_pos].strip() == "":
                    insert_pos += 1
                if insert_pos < len(lines) and not lines[insert_pos].strip().startswith(
                    "font_size"
                ):
                    lines.insert(insert_pos, f"font_size = {set_to}")
                    updates += 1
        else:
            # New section - append at end
            lines.append("")
            lines.append(canonical_header)
            lines.append(f"font_size = {set_to}")
            new_sections += 1
            updates += 1

    content = "\n".join(lines) + "\n"
    path.write_text(content)
    return updates


def main() -> None:
    if len(sys.argv) < 3:
        sys.exit(1)

    overflow_file = sys.argv[1]
    set_to = None
    for i, arg in enumerate(sys.argv[2:], 2):
        if arg == "--set-to" and i + 1 < len(sys.argv):
            set_to = float(sys.argv[i + 1])
            break

    if set_to is None:
        sys.exit(1)

    cards = parse_overflow_file(overflow_file)
    updated = update_toml(cards, set_to)
    print(f"Updated {updated} cards to font_size={set_to} ({len(cards)} unique cards)")


if __name__ == "__main__":
    main()
