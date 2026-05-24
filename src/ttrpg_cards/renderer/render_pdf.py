from __future__ import annotations


def write_pdf(html: str, output_path: str) -> None:
    """Render HTML to PDF via weasyprint."""
    from weasyprint import HTML

    HTML(string=html).write_pdf(output_path)
