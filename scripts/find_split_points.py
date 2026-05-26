"""Find split points for overflowed cards at minimum font size.

Usage:
    uv run python scripts/find_split_points.py cards/spells_mtg.html
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


def analyze_cards(page) -> list[dict]:
    """For each overflowed card, find the last visible child element text."""
    return page.evaluate("""() => {
        const results = [];
        const cardEls = document.querySelectorAll('.card');
        for (const card of cardEls) {
            const titleEl = card.querySelector('.title-text');
            const title = titleEl ? titleEl.textContent.trim() : 'unknown';

            const footerEl = card.querySelector('.footer-text');
            const footer = footerEl ? footerEl.textContent.trim() : '';

            const entriesEl = card.querySelector('.entries');
            if (!entriesEl) continue;

            const scrollH = entriesEl.scrollHeight;
            const clientH = entriesEl.clientHeight;
            const overflow = scrollH > clientH + 0.5;
            if (!overflow) continue;

            // Find last fully visible child
            let lastVisibleText = null;
            const children = entriesEl.children;
            for (let i = 0; i < children.length; i++) {
                const child = children[i];
                const childBottom = child.offsetTop + child.offsetHeight;
                // Slightly inside to account for rounding
                if (childBottom <= clientH + 1) {
                    if (child.tagName === 'P') {
                        lastVisibleText = child.textContent.trim();
                    } else if (child.tagName === 'UL') {
                        // Get the last visible li
                        const items = child.querySelectorAll('li');
                        for (const li of items) {
                            const liBottom = li.offsetTop + li.offsetHeight;
                            if (liBottom <= clientH + 1) {
                                lastVisibleText = li.textContent.trim();
                            }
                        }
                    }
                }
            }

            results.push({
                title,
                footer,
                overflow,
                entriesScrollH: scrollH,
                entriesClientH: clientH,
                lastVisibleText,
            });
        }
        return results;
    }""")


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(1)

    html_path = str(Path(sys.argv[1]).resolve())

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(f"file://{html_path}")
        page.wait_for_load_state("networkidle")

        cards = analyze_cards(page)
        browser.close()

    print(f"Found {len(cards)} overflowed cards")
    print()

    for c in cards:
        src_m = re.search(r"\(([A-Za-z0-9/-]+)\)", c["footer"]) if c["footer"] else None
        source = src_m.group(1) if src_m else "UNKNOWN"
        base_name = re.sub(r"\s*\[\d+/\d+\]\s*$", "", c["title"]).strip()
        needs_quoting = any(ch in base_name for ch in " .'/\"")

        header = (
            f'[cards.spells.mtg.{source}."{base_name}"]'
            if needs_quoting
            else f"[cards.spells.mtg.{source}.{base_name}]"
        )

        print(f"  {header}")
        print(f"  split_after = [{json.dumps(c['lastVisibleText'])}]")
        print()


if __name__ == "__main__":
    main()
