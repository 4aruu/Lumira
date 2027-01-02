"""A project PDF becomes a title and sectioned passages whose every line knows its page.

research.md R5: split at detected headings, pack whole lines into passages of about 1,000
characters with one line of overlap, and drop header/footer lines repeated on most pages.
"""

import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader

TARGET_CHARS = 1000  # a passage closes once it reaches this; a line is never split
MIN_CHARS = 200  # less readable text than this is no PDF to answer from
_HEADING_MAX_CHARS = 70
_HEADING_MAX_WORDS = 9
_TITLE_MAX_LINES = 3
_NUMBERED = re.compile(r"^(?:\d+(?:\.\d+)*[.)]?|[IVX]+\.)\s+\S")
_BULLET = re.compile(r"^[•\-–*●▪>]")
_SENTENCE_END = re.compile(r"[.!?:]$")
_LITTLE = frozenset("a an and as at by for from in of on or the to vs with".split())


class Unreadable(Exception):
    """The file can't be answered from. The message is shown to the exhibitor."""


@dataclass(frozen=True)
class Passage:
    section: str
    context_header: str
    lines: tuple[tuple[int, str], ...]  # (page, text), in reading order

    @property
    def page_start(self) -> int:
        return self.lines[0][0]

    @property
    def page_end(self) -> int:
        return self.lines[-1][0]

    @property
    def text(self) -> str:
        return "\n".join(text for _, text in self.lines)


@dataclass(frozen=True)
class ParsedPdf:
    title: str
    page_count: int
    lines: list[tuple[int, str]]  # every kept line once, in reading order
    passages: list[Passage]


def parse_pdf(path: Path) -> ParsedPdf:
    """Raises Unreadable when the file isn't a PDF or has no readable text."""
    try:
        pages = [page.extract_text() or "" for page in PdfReader(path).pages]
    except Exception as error:  # pypdf raises many types for a damaged file
        raise Unreadable("this file couldn't be opened as a PDF") from error

    page_lines = [_clean(text) for text in pages]
    page_lines = _without_repeats(page_lines)
    lines = [(number, line) for number, found in enumerate(page_lines, 1) for line in found]
    if sum(len(line) for _, line in lines) < MIN_CHARS:
        raise Unreadable("no readable text (is it a scan?)")

    headings = _headings(lines)
    title = _title(lines, headings, path.stem)
    return ParsedPdf(
        title=title,
        page_count=len(pages),
        lines=lines,
        passages=_pack(lines, headings, title),
    )


def _title(lines: list[tuple[int, str]], headings: set[int], stem: str) -> str:
    """The few lines above the first numbered heading, else the first heading, else the name.

    A title often wraps ("Smart Bus Detection ... using" / "OpenCV, YOLO and OCR").
    """
    first = next(
        (i for i in sorted(headings) if lines[i][0] == 1 and _NUMBERED.match(lines[i][1])), None
    )
    if first and first <= _TITLE_MAX_LINES:
        return " ".join(line for _, line in lines[:first])
    return next((lines[i][1] for i in sorted(headings)), stem)


def _clean(text: str) -> list[str]:
    return [line for raw in text.splitlines() if (line := re.sub(r"\s+", " ", raw).strip())]


def _without_repeats(pages: list[list[str]]) -> list[list[str]]:
    """Drop short lines found on more than half the pages, ignoring digits ("Page 3")."""
    if len(pages) < 3:
        return pages

    def shape(line: str) -> str:
        return re.sub(r"\d+", "#", line.lower())

    counts = Counter(shape(line) for page in pages for line in set(page) if len(line) <= 80)
    repeated = {key for key, count in counts.items() if count > len(pages) / 2}
    return [[line for line in page if shape(line) not in repeated] for page in pages]


def headings(lines: list[tuple[int, str]]) -> set[int]:
    """Indexes of the (page, text) lines that look like headings."""
    return _headings(lines)


def _headings(lines: list[tuple[int, str]]) -> set[int]:
    """Indexes of lines that look like headings."""
    found = set()
    for i, (page, line) in enumerate(lines):
        if not _heading_shaped(line):
            continue
        if _NUMBERED.match(line):
            found.add(i)
            continue
        # An unnumbered heading starts a page or follows a finished sentence or heading,
        # so the second half of a wrapped title isn't taken for a new section.
        starts_page = i == 0 or lines[i - 1][0] != page
        if starts_page or _SENTENCE_END.search(lines[i - 1][1]):
            found.add(i)
    return found


def _heading_shaped(line: str) -> bool:
    if len(line) > _HEADING_MAX_CHARS or _BULLET.match(line) or line.endswith((".", ",", ";")):
        return False
    words = line.split()
    if len(words) > _HEADING_MAX_WORDS:
        return False
    if _NUMBERED.match(line):
        return True
    letters = [c for c in line if c.isalpha()]
    if letters and all(c.isupper() for c in letters):
        return True
    significant = [w for w in words if w[:1].isalpha() and w.lower() not in _LITTLE]
    return bool(significant) and all(w[0].isupper() for w in significant)


def _pack(lines: list[tuple[int, str]], headings: set[int], title: str) -> list[Passage]:
    passages: list[Passage] = []
    section = ""
    current: list[tuple[int, str]] = []
    fresh = 0  # lines in `current` that aren't the carried-over overlap

    def close() -> None:
        if fresh:
            header = f"{title} › {section}" if section and section not in title else title
            passages.append(Passage(section=section, context_header=header, lines=tuple(current)))

    for i, line in enumerate(lines):
        if i in headings and fresh:
            close()
            current, fresh = [], 0
        if i in headings:
            section = line[1]
        current.append(line)
        fresh += 1
        if sum(len(text) for _, text in current) >= TARGET_CHARS:
            close()
            current, fresh = [current[-1]], 0
    close()
    return passages
