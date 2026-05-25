from __future__ import annotations

from ..models import CardSize, CardType

FONT_DIR = "/usr/share/fonts/opentype/opendyslexic"
FONT_FAMILY = "OpenDyslexic"

CARD_COLORS: dict[CardType, dict[str, str]] = {
    CardType.SPELL: {
        "bg": "#F2EBD9",
        "border": "#C03E2E",
        "meta": "#C03E2E",
        "text": "#000000",
    },
    CardType.SPELL_WITH_MATERIAL: {
        "bg": "#F2EBD9",
        "border": "#C03E2E",
        "meta": "#C03E2E",
        "text": "#000000",
    },
    CardType.FEAT: {
        "bg": "#F2EBD9",
        "border": "#8E44AD",
        "meta": "#8E44AD",
        "text": "#000000",
    },
    CardType.FEATURE: {
        "bg": "#F2EBD9",
        "border": "#8E44AD",
        "meta": "#8E44AD",
        "text": "#000000",
    },
    CardType.RACIAL_FEATURE: {
        "bg": "#F2EBD9",
        "border": "#8E44AD",
        "meta": "#8E44AD",
        "text": "#000000",
    },
}

CARD_DIMS: dict[CardSize, dict[str, float]] = {
    CardSize.MTG: {
        "card_w": 63.5,
        "card_h": 88.9,
        "boxrule": 1.5,
        "arc": 2.0,
        "pad_lr": 1.0,
        "pad_top": 1.5,
        "pad_bot": 0.5,
        "gap": 2.646,
        "page_w": 279.4,
        "page_h": 215.9,
        "cols": 4,
        "rows": 2,
    },
    CardSize.THREE_BY_FIVE: {
        "card_w": 76.2,
        "card_h": 127.0,
        "boxrule": 2.0,
        "arc": 3.0,
        "pad_lr": 1.0,
        "pad_top": 2.0,
        "pad_bot": 0.5,
        "gap": 2.646,
        "page_w": 215.9,
        "page_h": 279.4,
        "cols": 2,
        "rows": 2,
    },
}


def colors(card_type: CardType) -> dict[str, str]:
    return CARD_COLORS.get(card_type, CARD_COLORS[CardType.SPELL])


def dims(size: CardSize) -> dict[str, float]:
    return CARD_DIMS.get(size, CARD_DIMS[CardSize.MTG])


def grid_positions(size: CardSize) -> list[tuple[int, int]]:
    d = dims(size)
    cols, rows = int(d["cols"]), int(d["rows"])
    return [(c, r) for r in range(rows) for c in range(cols)]


_FONT_URL = (
    "https://forge.hackers.town/antijingoist/opendyslexic"
    "/src/commit/48218028cc8bd9f4f244cd4ce4049e6c879d4d1a/compiled"
)

_FONT_FILES: dict[str, str] = {
    "regular": "OpenDyslexic-Regular.otf",
    "bold": "OpenDyslexic-Bold.otf",
    "italic": "OpenDyslexic-Italic.otf",
    "bolditalic": "OpenDyslexic-BoldItalic.otf",
}


def font_css(for_html: bool = False) -> str:
    base = _FONT_URL if for_html else f"file://{FONT_DIR}"
    return f"""
@font-face {{
  font-family: '{FONT_FAMILY}';
  src: url('{base}/{_FONT_FILES["regular"]}') format('opentype');
}}
@font-face {{
  font-family: '{FONT_FAMILY}';
  src: url('{base}/{_FONT_FILES["bold"]}') format('opentype');
  font-weight: bold;
}}
@font-face {{
  font-family: '{FONT_FAMILY}';
  src: url('{base}/{_FONT_FILES["italic"]}') format('opentype');
  font-style: italic;
}}
@font-face {{
  font-family: '{FONT_FAMILY}';
  src: url('{base}/{_FONT_FILES["bolditalic"]}') format('opentype');
  font-weight: bold;
  font-style: italic;
}}
"""


def page_css(size: CardSize) -> str:
    d = dims(size)
    fw, fh = d["page_w"], d["page_h"]
    return f"""
@page {{
  size: {fw}mm {fh}mm;
  margin: 0;
}}
body {{
  margin: 0;
  padding: 0;
}}
.page {{
  position: relative;
  width: {fw}mm;
  height: {fh}mm;
  overflow: hidden;
}}
.page:not(:last-child) {{
  page-break-after: always;
}}
"""


def card_base_css() -> str:
    return (
        """
.card {
  position: absolute;
  overflow: hidden;
  box-sizing: border-box;
}
.card-inner {
  display: flex;
  flex-direction: column;
  height: 100%;
  box-sizing: border-box;
  font-family: '"""
        + FONT_FAMILY
        + """', serif;
  hyphens: auto;
  word-wrap: break-word;
  overflow-wrap: break-word;
}
.title-text {
  text-align: center;
  font-weight: bold;
  font-size: 8.5pt;
  line-height: 1.2;
  color: var(--meta);
  margin: 0 0 1.5mm 0;
  padding-top: 0.3mm;
}
.stats {
  border-collapse: collapse;
  table-layout: fixed;
}
.stats td {
  padding: 0;
  vertical-align: top;
}
.stats td:first-child {
  border-right-style: solid;
  border-right-width: 1pt;
}
.statlabel {
  font-weight: bold;
  font-size: 7pt;
  line-height: 8.5pt;
  color: var(--meta);
}
.statvalue {
  font-size: 6.5pt;
  line-height: 8pt;
  color: var(--text);
}
.material {
  font-size: 6pt;
  font-style: italic;
  color: var(--text);
}
.entries {
  flex: 1;
  overflow: hidden;
  color: var(--text);
  font-size: var(--cardtext-size);
  line-height: var(--baselineskip);
}
.entries p {
  margin: 0 0 0.15em 0;
}
.entries p:last-child {
  margin-bottom: 0;
}
.entries ul {
  margin: 0;
  padding-left: 1em;
  list-style-type: disc;
}
.entries ul:first-child {
  margin-top: 0;
}
.entries li {
  margin: 0 0 0.1em 0;
}
.entries li:last-child {
  margin-bottom: 0;
}
.footer {
  margin-top: auto;
}
.footer-text {
  font-size: 6pt;
  line-height: 7.5pt;
  display: flex;
  justify-content: space-between;
  color: var(--text);
  margin-top: 0.3mm;
}
"""
    )
