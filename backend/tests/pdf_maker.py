"""Small text PDFs for tests: one list of lines per page."""

from pathlib import Path

from fpdf import FPDF


def make_pdf(path: Path, pages: list[list[str]]) -> Path:
    pdf = FPDF()
    pdf.set_auto_page_break(auto=False)
    pdf.set_font("Helvetica", size=10)
    for lines in pages:
        pdf.add_page()
        for line in lines:
            pdf.cell(0, 6, line, new_x="LMARGIN", new_y="NEXT")
    pdf.output(str(path))
    return path


def filler(topic: str, count: int) -> list[str]:
    """Sentences about one topic, each its own line."""
    line = "The {topic} detail number {n} is described here in plain words."
    return [line.format(topic=topic, n=n) for n in range(count)]
