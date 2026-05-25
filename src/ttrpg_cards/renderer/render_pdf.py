from __future__ import annotations

from weasyprint import HTML


def write_pdf(html: str, output_path: str) -> None:
    """Render HTML to PDF via weasyprint."""
    HTML(string=html).write_pdf(output_path)
