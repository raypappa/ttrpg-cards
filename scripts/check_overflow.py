#!/usr/bin/env python3
"""Check generated card HTML for text overflow using Playwright.

Either loads existing browser-ready HTML produced by the main ttrpg-cards
pipeline, or generates HTML on the fly via the project's own generators.
Renders in Chromium and checks every card's .entries element for overflow.

Usage:
    # Check an existing HTML file:
    uv run scripts/check_overflow.py cards/spells_phb.html

    # Check sibling HTML of a PDF:
    uv run scripts/check_overflow.py cards/spells_phb.pdf

    # Check all HTML files in a directory:
    uv run scripts/check_overflow.py cards/

    # Generate and check on the fly (uses the project's own generators):
    uv run scripts/check_overflow.py --generate spells --source PHB --class Wizard
    uv run scripts/check_overflow.py --generate feats --source PHB
    uv run scripts/check_overflow.py --generate class-features --class Fighter
    uv run scripts/check_overflow.py --generate racial-features --race Elf

    # JSON output (machine-readable, suppresses human-readable output):
    uv run scripts/check_overflow.py --generate spells --source PHB --json
    uv run scripts/check_overflow.py cards/ --json
"""

from __future__ import annotations

import json
import re
import shutil
import sys
import tempfile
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

LAST_VISIBLE_WORDS_JS = """el => {
    var containerHeight = el.clientHeight;
    var containerScrollHeight = el.scrollHeight;

    if (containerScrollHeight <= containerHeight) return "";

    // Scroll element into viewport so getClientRects works reliably
    el.scrollIntoView({block: 'start'});

    // Re-capture rect AFTER scroll
    var containerRect = el.getBoundingClientRect();
    var containerBottom = containerRect.top + containerHeight;

    // Collect all text nodes and build a global character index
    var textNodes = [];
    var charMap = [];  // [{node, charIdx, global}]
    var globalIdx = 0;
    var walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT, null, false);
    var node;
    while (node = walker.nextNode()) {
        if (node.textContent.trim().length > 0) {
            var text = node.textContent;
            textNodes.push(node);
            for (var j = 0; j < text.length; j++) {
                charMap.push({node: node, charIdx: j, global: globalIdx});
                globalIdx++;
            }
        }
    }

    if (charMap.length === 0) return "";

    // Binary search for the last FULLY visible character
    // A character is fully visible only if its bottom edge is within the container
    var lo = 0, hi = charMap.length - 1;
    var lastVisibleGlobal = -1;

    function isCharFullyVisible(gIdx) {
        var info = charMap[gIdx];
        var range = document.createRange();
        range.setStart(info.node, info.charIdx);
        range.setEnd(info.node, info.charIdx + 1);
        var rects = range.getClientRects();
        if (rects.length === 0) return false;
        for (var r = 0; r < rects.length; r++) {
            if (rects[r].bottom <= containerBottom) return true;
        }
        return false;
    }

    // First check if the last character is fully visible
    if (isCharFullyVisible(hi)) {
        lastVisibleGlobal = hi;
    } else {
        // Binary search for the boundary
        while (lo <= hi) {
            var mid = Math.floor((lo + hi) / 2);
            if (isCharFullyVisible(mid)) {
                lastVisibleGlobal = mid;
                lo = mid + 1;
            } else {
                hi = mid - 1;
            }
        }
    }

    if (lastVisibleGlobal < 0) return "";

    // Extract text up to lastVisibleGlobal
    var fullText = el.textContent;
    var cutoff = lastVisibleGlobal;

    // Snap to word boundary: if next char is not a space, back up to last space
    if (cutoff < fullText.length && fullText[cutoff] !== ' ' && fullText[cutoff] !== '\\n') {
        var lastSpace = fullText.lastIndexOf(' ', cutoff);
        if (lastSpace > 0) cutoff = lastSpace;
    }

    var lastVisible = fullText.substring(0, cutoff).trim();

    // Return tail of last visible text (up to ~80 chars, word-aligned)
    if (lastVisible.length > 80) {
        var tail = lastVisible.slice(-80);
        // Snap to word boundary at start
        var firstSpace = tail.indexOf(' ');
        if (firstSpace > 0) {
            tail = tail.substring(firstSpace + 1);
        }
        // Fix merged sentence boundaries
        tail = tail.replace(/([.!?;:])([A-Z])/g, '$1 $2');
        // Stop on punctuation: return everything after the FIRST punctuation mark
        // (the end of the last complete visible sentence)
        var firstPunct = -1;
        for (var i = 0; i < tail.length; i++) {
            var ch = tail[i];
            if (ch === '.' || ch === '!' || ch === '?' || ch === ';' || ch === ':') {
                firstPunct = i;
                break;
            }
        }
        if (firstPunct >= 0 && firstPunct < tail.length - 1) {
            return tail.substring(firstPunct + 1).trim();
        }
        return tail;
    }
    // For short text, also stop on first punctuation
    var firstPunct = -1;
    for (var i = 0; i < lastVisible.length; i++) {
        var ch = lastVisible[i];
        if (ch === '.' || ch === '!' || ch === '?' || ch === ';' || ch === ':') {
            firstPunct = i;
            break;
        }
    }
    if (firstPunct >= 0 && firstPunct < lastVisible.length - 1) {
        return lastVisible.substring(firstPunct + 1).trim();
    }
    return lastVisible;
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


def _patch_fonts_for_browser(html: str) -> str:
    """Replace file:// font paths with the remote URL version for browser rendering."""
    from ttrpg_cards.renderer.styles import font_css  # noqa: PLC0415

    url_css = font_css(for_html=True)
    result = re.sub(r"@font-face\s*\{[^}]*?\}\s*", "", html, flags=re.DOTALL)
    return result.replace("<style>", "<style>" + url_css, 1)


def _generate_html(
    card_type: str,
    size: str,
    source: str | None = None,
    spell_class: str | None = None,
    class_name: str | None = None,
    race_name: str | None = None,
    font_size: float | None = None,
) -> Path:
    """Generate HTML via the project's own generators. Returns path to temp HTML file."""
    from ttrpg_cards.config import find_config, load_config  # noqa: PLC0415
    from ttrpg_cards.models import CardSize  # noqa: PLC0415

    card_size = CardSize(size)
    tmpdir = Path(tempfile.mkdtemp(prefix="ttrpg_overflow_"))

    # Load config so per-card font sizes are available
    config_path = find_config(None)
    config = load_config(config_path) if config_path else None

    if card_type == "spells":
        from ttrpg_cards.generator import generate_spells  # noqa: PLC0415

        generate_spells(
            output_dir=str(tmpdir),
            size=card_size,
            source=source,
            spell_class=spell_class,
            cli_font_size=font_size,
            config=config,
            write_pdf=False,
        )
    elif card_type == "feats":
        from ttrpg_cards.generator import generate_feats  # noqa: PLC0415

        generate_feats(
            output_dir=str(tmpdir),
            size=card_size,
            source=source,
            cli_font_size=font_size,
            config=config,
            write_pdf=False,
        )
    elif card_type == "class-features":
        from ttrpg_cards.generator import generate_class_features  # noqa: PLC0415

        generate_class_features(
            output_dir=str(tmpdir),
            size=card_size,
            source=source,
            class_name=class_name,
            cli_font_size=font_size,
            config=config,
            write_pdf=False,
        )
    elif card_type == "racial-features":
        from ttrpg_cards.generator import generate_racial_features  # noqa: PLC0415

        generate_racial_features(
            output_dir=str(tmpdir),
            size=card_size,
            source=source,
            race_name=race_name,
            cli_font_size=font_size,
            config=config,
            write_pdf=False,
        )
    else:
        click.echo(f"Unknown card type: {card_type}", err=True)
        sys.exit(1)

    html_files = sorted(tmpdir.glob("*.html"))
    if not html_files:
        click.echo("No HTML generated. Check your filters.", err=True)
        sys.exit(1)

    return html_files[0]


def _extract_card_title(card_el: object) -> str:
    """Extract the title text from a card element."""
    title_el = card_el.query_selector(".title-text")  # ty: ignore[unresolved-attribute]
    return title_el.inner_text().strip() if title_el else "(no title)"


@click.command()  # type: ignore[misc]
@click.argument("input_path", type=click.Path(exists=True), required=False)
@click.option(
    "--generate",
    "generate_type",
    type=click.Choice(["spells", "feats", "class-features", "racial-features"]),
    help="Generate HTML on the fly using the project's own generators",
)
@click.option(
    "-s",
    "--size",
    "card_size",
    type=click.Choice(["mtg", "3x5"]),
    default="mtg",
    help="Card size for generation (default: mtg)",
)
@click.option("--source", type=str, default=None, help="Filter by source (e.g. PHB)")
@click.option("--class", "spell_class", type=str, default=None, help="Filter by spell class")
@click.option("--class-name", type=str, default=None, help="Filter by class name (class-features)")
@click.option("--race", type=str, default=None, help="Filter by race name (racial-features)")
@click.option(
    "--font-size",
    type=float,
    default=None,
    help="Font size override for generation (pt)",
)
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
@click.option(
    "--json",
    "-j",
    "json_output",
    is_flag=True,
    help="Output results as JSON (suppresses human-readable output)",
)
def main(
    input_path: str | None,
    generate_type: str | None,
    card_size: str,
    source: str | None,
    spell_class: str | None,
    class_name: str | None,
    race: str | None,
    font_size: float | None,
    headful: bool,
    pause: bool,
    json_output: bool,
) -> None:
    """Check card HTML for text overflow using a headless browser."""
    from playwright.sync_api import sync_playwright  # noqa: PLC0415

    # --pause implies --headful
    headful = headful or pause

    generated_tmp: Path | None = None
    if generate_type:
        click.echo(f"Generating HTML for {generate_type} ({card_size})...", err=json_output)
        generated_tmp = _generate_html(
            card_type=generate_type,
            size=card_size,
            source=source,
            spell_class=spell_class,
            class_name=class_name,
            race_name=race,
            font_size=font_size,
        )
        html = generated_tmp.read_text(encoding="utf-8")
        html = _patch_fonts_for_browser(html)
        generated_tmp.write_text(html, encoding="utf-8")
        html_files: list[Path] = [generated_tmp]
        click.echo(f"Generated {generated_tmp.name}.", err=json_output)
    elif input_path:
        html_files = _resolve_html_path(input_path)
        if not html_files:
            click.echo("No HTML files found.")
            sys.exit(0)
        # Patch fonts for browser rendering (saved HTML has @font-face stripped)
        for hf in html_files:
            html = hf.read_text(encoding="utf-8")
            patched = _patch_fonts_for_browser(html)
            if patched != html:
                hf.write_text(patched, encoding="utf-8")
    else:
        click.echo("Error: provide an INPUT_PATH or use --generate.", err=True)
        sys.exit(1)

    click.echo(f"Checking {len(html_files)} HTML file(s)...", err=json_output)

    total_overflow = 0
    total_cards = 0
    file_results: list[dict] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not headful)
        page = browser.new_page()

        for html_file in html_files:
            click.echo(f"\n--- {html_file.name} ---", err=json_output)

            overflow_results: list[dict[str, int | str]] = []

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

            file_result: dict[str, object] = {
                "file": html_file.name,
                "total_cards": card_count,
                "overflow_count": len(overflow_results),
                "overflow_cards": overflow_results,
            }
            file_results.append(file_result)

            if overflow_results:
                total_overflow += len(overflow_results)
                click.echo(
                    f"OVERFLOW: {len(overflow_results)} of {card_count} cards:", err=json_output
                )
                for result in overflow_results:
                    click.echo(
                        f'  #{int(result["index"]) + 1}: "{result["title"]}"', err=json_output
                    )
                    last_vis = result.get("last_visible", "")
                    if last_vis:
                        click.echo(f'      ends at: "{last_vis}"', err=json_output)
            else:
                click.echo(f"OK — all {card_count} cards fit.", err=json_output)

        if pause:
            click.echo("\nBrowser is open. Press Enter to close and exit...")
            input()

        browser.close()

    # Cleanup temp file if generated
    if generated_tmp:
        shutil.rmtree(generated_tmp.parent)

    # Build final output
    output: dict[str, object] = {
        "files": file_results,
        "summary": {
            "total_files": len(html_files),
            "total_cards": total_cards,
            "total_overflow": total_overflow,
        },
    }

    if json_output:
        click.echo(json.dumps(output, indent=2))
    else:
        click.echo("")
        if total_overflow:
            click.echo(
                f"TOTAL: {total_overflow} of {total_cards} cards overflow across {len(html_files)} file(s)."
            )
        else:
            click.echo(f"OK — all {total_cards} cards fit across {len(html_files)} file(s).")

    sys.exit(1 if total_overflow else 0)


if __name__ == "__main__":
    main()
