from __future__ import annotations

import re
from pathlib import Path

from weasyprint import HTML


def write_pdf(html: str, output_path: str) -> None:
    """Render HTML to PDF via weasyprint, also save the HTML alongside."""
    html_path = Path(output_path).with_suffix(".html")
    html_for_web = re.sub(
        r"@font-face\s*\{[^}]*?\}\s*",
        "",
        html,
        flags=re.DOTALL,
    )
    html_path.write_text(html_for_web, encoding="utf-8")

    HTML(string=html).write_pdf(output_path)
