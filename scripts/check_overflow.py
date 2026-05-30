#!/usr/bin/env python3
"""Check generated card HTML for text overflow using Playwright.

Loads browser-ready HTML produced by the main ttrpg-cards pipeline,
renders it in Chromium, and checks every card's .entries element for
overflow using the standard clientWidth/scrollWidth technique.

Usage:
    # Generate HTML first:
    uv run ttrpg-cards spells --source PHB --class Wizard
    # Then check:
    uv run scripts/check_overflow.py cards/spells_phb.html

    # Or pass the PDF path (script finds the sibling .html):
    uv run scripts/check_overflow.py cards/spells_phb.pdf

    # Or pass a directory to check all HTML files:
    uv run scripts/check_overflow.py cards/
"""

from __future__ import annotations

import sys
from pathlib import Path

import click

OVERFLOW_CHECK_JS = """el => {
    var curOverflow = el.style.overflow;
    if (!curOverflow || curOverflow === "visible")
        el.style.overflow = "hidden";
    var isOverflowing = el.clientWidth < el.scrollWidth
        || el.clientHeight < el.scrollHeight;
    el.style.overflow = curOverflow;
    return isOverflowing;
}"""

OVERFLOW_TEXT_JS = """el => {
    // Find which child elements extend past the visible area.
    var containerRect = el.getBoundingClientRect();
    var containerBottom = containerRect.bottom;
    var overflowParts = [];
    var children = el.querySelectorAll('p, li');
    for (var i = 0; i < children.length; i++) {
        var childRect = children[i].getBoundingClientRect();
        if (childRect.bottom > containerBottom + 1) {  // 1px tolerance
            overflowParts.push(children[i].textContent.trim());
        }
    }
    return overflowParts;
}"""

LAST_VISIBLE_WORDS_JS = """el => {
    var containerRect = el.getBoundingClientRect();
    var containerHeight = containerRect.height;
    var containerWidth = containerRect.width;

    // Temporarily make overflow visible so we can measure full content height
    var origOverflow = el.style.overflow;
    el.style.overflow = 'visible';
    var fullHeight = el.scrollHeight;
    el.style.overflow = origOverflow;

    // If content barely overflows, return empty (nothing meaningful cut)
    if (fullHeight <= containerHeight + 2) return "";

    // Binary search on text content to find the cutoff point.
    // Use a hidden test div with the same styles.
    var fullText = el.textContent;
    var testDiv = document.createElement('div');
    var cs = window.getComputedStyle(el);
    testDiv.style.cssText = 'position:absolute;visibility:hidden;overflow:visible;'
        + 'width:' + containerWidth + 'px;'
        + 'font-family:' + cs.fontFamily + ';'
        + 'font-size:' + cs.fontSize + ';'
        + 'line-height:' + cs.lineHeight + ';'
        + 'padding:' + cs.padding + ';'
        + 'box-sizing:' + cs.boxSizing + ';'
        + 'word-wrap:' + cs.wordWrap + ';'
        + 'overflow-wrap:' + cs.overflowWrap + ';'
        + 'hyphens:' + cs.hyphens + ';';
    document.body.appendChild(testDiv);

    var low = 0, high = fullText.length, bestFit = 0;
    while (low <= high) {
        var mid = Math.floor((low + high) / 2);
        testDiv.textContent = fullText.substring(0, mid);
        if (testDiv.scrollHeight <= containerHeight) {
            bestFit = mid;
            low = mid + 1;
        } else {
            high = mid - 1;
        }
    }

    document.body.removeChild(testDiv);

    var lastVisible = fullText.substring(0, bestFit).trim();
    // Trim back to the last word boundary so we don't cut mid-word
    var lastSpace = lastVisible.lastIndexOf(' ');
    if (lastSpace > 0) {
        lastVisible = lastVisible.substring(0, lastSpace);
    }
    return lastVisible.length > 60 ? "..." + lastVisible.slice(-60) : lastVisible;
}"""


def _resolve_html_path(input_path: str) -> list[Path]:
    """Resolve input to a list of HTML files to check."""
    p = Path(input_path)
    if p.is_dir():
        return sorted(p.glob("*.html"))
    if p.is_file() and p.suffix == ".pdf":
        sibling = p.with_suffix(".html")
        if sibling.exists():
            return [sibling]
        click.echo(f"No sibling HTML found for {p}", err=True)
        sys.exit(1)
    if p.is_file() and p.suffix == ".html":
        return [p]
    click.echo(f"Path not found: {p}", err=True)
    sys.exit(1)


def _extract_card_title(card_el: object) -> str:
    """Extract the title text from a card element."""
    title_el = card_el.query_selector(".title-text")  # ty: ignore[unresolved-attribute]
    return title_el.inner_text().strip() if title_el else "(no title)"


@click.command()  # type: ignore[misc]
@click.argument("input_path", type=click.Path(exists=True))
@click.option(
    "--headful",
    is_flag=True,
    help="Show the browser window (implied by --pause)",
)
@click.option(
    "--pause",
    is_flag=True,
    help="Keep the browser open at the end until Enter is pressed",
)
def main(
    input_path: str,
    headful: bool,
    pause: bool,
) -> None:
    """Check card HTML for text overflow using a headless browser."""
    from playwright.sync_api import sync_playwright  # noqa: PLC0415

    # --pause implies --headful
    headful = headful or pause

    html_files = _resolve_html_path(input_path)
    if not html_files:
        click.echo("No HTML files found.")
        sys.exit(0)

    click.echo(f"Checking {len(html_files)} HTML file(s)...")

    total_overflow = 0
    total_cards = 0

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not headful)
        page = browser.new_page()

        for html_file in html_files:
            click.echo(f"\n--- {html_file.name} ---")

            overflow_results: list[dict] = []

            page.goto(f"file://{html_file.resolve()}")
            page.wait_for_load_state("networkidle")

            entries_divs = page.query_selector_all(".entries")
            card_count = len(entries_divs)
            total_cards += card_count

            for idx, entries_el in enumerate(entries_divs):
                is_overflowing = entries_el.evaluate(OVERFLOW_CHECK_JS)
                if is_overflowing:
                    card_el = entries_el.query_selector("xpath=ancestor::div[@class='card']")
                    title = _extract_card_title(card_el) if card_el else f"card #{idx}"
                    last_visible = entries_el.evaluate(LAST_VISIBLE_WORDS_JS)
                    overflow_results.append(
                        {
                            "index": idx,
                            "title": title,
                            "last_visible": last_visible,
                        }
                    )

            if overflow_results:
                total_overflow += len(overflow_results)
                click.echo(f"OVERFLOW: {len(overflow_results)} of {card_count} cards:")
                for result in overflow_results:
                    click.echo(f'  #{result["index"] + 1}: "{result["title"]}"')
                    last_vis = result.get("last_visible", "")
                    if last_vis:
                        click.echo(f'      ends at: "{last_vis}"')
            else:
                click.echo(f"OK — all {card_count} cards fit.")

        if pause:
            click.echo("\nBrowser is open. Press Enter to close and exit...")
            input()

        browser.close()

    click.echo("")
    if total_overflow:
        click.echo(
            f"TOTAL: {total_overflow} of {total_cards} cards overflow across {len(html_files)} file(s)."
        )
        sys.exit(1)
    else:
        click.echo(f"OK — all {total_cards} cards fit across {len(html_files)} file(s).")
        sys.exit(0)


if __name__ == "__main__":
    main()
