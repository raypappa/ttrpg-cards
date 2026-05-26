"""Check which cards have overflowed text in the generated HTML using Playwright.

Usage:
    uv run python scripts/check_overflow.py cards/spells_mtg.html --font-size 8.5
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


def parse_card_name_from_footer(page) -> list[dict]:
    """Extract card info from the rendered page."""
    return page.evaluate("""() => {
        const results = [];
        const cardEls = document.querySelectorAll('.card');
        for (const card of cardEls) {
            const inner = card.querySelector('.card-inner');
            if (!inner) continue;

            const titleEl = card.querySelector('.title-text');
            const title = titleEl ? titleEl.textContent.trim() : 'unknown';

            const footerEl = card.querySelector('.footer-text');
            const footer = footerEl ? footerEl.textContent.trim() : '';

            const entriesEl = card.querySelector('.entries');
            let overflow = false;
            let scrollH = 0, clientH = 0;
            if (entriesEl) {
                scrollH = entriesEl.scrollHeight;
                clientH = entriesEl.clientHeight;
                overflow = scrollH > clientH + 0.5;
            }

            const cardScrollH = card.scrollHeight;
            const cardClientH = card.clientHeight;
            const cardOverflow = cardScrollH > cardClientH + 0.5;

            results.push({
                title,
                footer,
                overflow,
                cardOverflow,
                entriesScrollH: scrollH,
                entriesClientH: clientH,
                cardScrollH,
                cardClientH,
            });
        }
        return results;
    }""")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("html_file", help="Path to the HTML file to check")
    parser.add_argument(
        "--font-size", type=float, default=None, help="Font size used (for display)"
    )
    args = parser.parse_args()

    html_path = str(Path(args.html_file).resolve())
    font_size_label = args.font_size if args.font_size is not None else "default"

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(f"file://{html_path}")

        page.wait_for_load_state("networkidle")

        cards = parse_card_name_from_footer(page)

        overflowed = [c for c in cards if c["overflow"] or c["cardOverflow"]]
        ok = [c for c in cards if not c["overflow"] and not c["cardOverflow"]]

        print(f"Checked {len(cards)} cards at font-size {font_size_label}:")
        print(f"  OK: {len(ok)}")
        print(f"  Overflow: {len(overflowed)}")
        print()

        if overflowed:
            print("Overflowed cards:")
            print("=" * 70)
            for c in overflowed:
                print(f"  {c['title']}")
                print(f"    footer: {c['footer']}")
                print(
                    f"    entries: scrollH={c['entriesScrollH']:.1f} clientH={c['entriesClientH']:.1f} "
                    f"({'OVERFLOW' if c['overflow'] else 'OK'})"
                )
                if c["cardOverflow"] and not c["overflow"]:
                    print(
                        f"    card: scrollH={c['cardScrollH']:.1f} clientH={c['cardClientH']:.1f} (OVERFLOW)"
                    )
                print()

        browser.close()

    return len(overflowed)


if __name__ == "__main__":
    sys.exit(main())
