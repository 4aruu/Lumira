"""A project PDF becomes a title and sectioned passages whose every line knows its page.

research.md R5: split at detected headings, pack whole lines into passages of about 1,000
characters with one line of overlap, and drop header/footer lines repeated on most pages.

Only what a reader can see is kept (security audit 2027-01-02, finding 1): text drawn in
near-white, in an invisible text mode, too small to read or off the page is dropped, and so is
a line written to an AI instead of a reader. Both are kept in `held_back` with the reason.
"""

import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from pypdf import PageObject, PdfReader

from services.safety import speaks_to_an_ai

# Bumped whenever the same PDF would give different lines, so every PDF is indexed again.
PARSER_VERSION = 2

TARGET_CHARS = 1000  # a passage closes once it reaches this; a line is never split
MIN_CHARS = 200  # less readable text than this is no PDF to answer from
_HEADING_MAX_CHARS = 70
_HEADING_MAX_WORDS = 9
_TITLE_MAX_LINES = 3
_NUMBERED = re.compile(r"^(?:\d+(?:\.\d+)*[.)]?|[IVX]+\.)\s+\S")
_BULLET = re.compile(r"^[•\-–*●▪>]")
_SENTENCE_END = re.compile(r"[.!?:]$")
_LITTLE = frozenset("a an and as at by for from in of on or the to vs with".split())

# --- Text a reader can't see ---
_NEAR_WHITE = 0.9  # every colour channel at least this bright (0-1)
_MIN_POINTS = 2.0  # smaller text can't be read on a page
_PAGE_SLACK = 5.0  # points around the page still counted as on it
_INVISIBLE_MODES = {3, 7}  # text render modes that paint nothing
_MIN_CUT = 3  # a hidden fragment shorter than this is left inside a visible line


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
class HeldBack:
    """A line, or part of one, that is in the file but never answered from."""

    page: int
    text: str
    reason: str  # "hidden" (a reader can't see it) or "to_ai" (it instructs the model)


@dataclass(frozen=True)
class ParsedPdf:
    title: str
    page_count: int
    lines: list[tuple[int, str]]  # every kept line once, in reading order
    passages: list[Passage]
    held_back: tuple[HeldBack, ...] = ()


def parse_pdf(path: Path) -> ParsedPdf:
    """Raises Unreadable when the file isn't a PDF or has no readable text."""
    held_back: list[HeldBack] = []
    try:
        page_lines = [
            _visible_lines(page, number, held_back)
            for number, page in enumerate(PdfReader(path).pages, 1)
        ]
    except Exception as error:  # pypdf raises many types for a damaged file
        raise Unreadable("this file couldn't be opened as a PDF") from error
    page_count = len(page_lines)

    for number, found in enumerate(page_lines, 1):
        held_back.extend(HeldBack(number, line, "to_ai") for line in found if speaks_to_an_ai(line))
    page_lines = [[line for line in found if not speaks_to_an_ai(line)] for found in page_lines]
    page_lines = _without_repeats(page_lines)
    lines = [(number, line) for number, found in enumerate(page_lines, 1) for line in found]
    if sum(len(line) for _, line in lines) < MIN_CHARS:
        raise Unreadable("no readable text (is it a scan?)")

    headings = _headings(lines)
    title = _title(lines, headings, path.stem)
    return ParsedPdf(
        title=title,
        page_count=page_count,
        lines=lines,
        passages=_pack(lines, headings, title),
        held_back=tuple(held_back),
    )


# ---- What a reader can see ----------------------------------------------------------------


def _visible_lines(page: PageObject, number: int, held_back: list[HeldBack]) -> list[str]:
    """The page's lines as pypdf reads them, less any text a reader can't see.

    pypdf reports each piece of text with the drawing state it was painted in; a piece painted
    near-white, in an invisible mode, too small or off the page is hidden. A page with nothing
    hidden gives exactly pypdf's lines. Otherwise a line made only of hidden text is dropped
    and hidden pieces inside a visible line are cut out.
    """
    box = page.mediabox
    bounds = (
        float(box.left) - _PAGE_SLACK,
        float(box.bottom) - _PAGE_SLACK,
        float(box.right) + _PAGE_SLACK,
        float(box.top) + _PAGE_SLACK,
    )
    state = {"fill": (0.0, 0.0, 0.0), "mode": 0}
    saved: list[dict] = []
    visible: list[str] = []
    hidden: list[str] = []

    def before(operator: bytes | str, operands: list, _cm: list, _tm: list) -> None:
        op = operator.decode("latin-1") if isinstance(operator, bytes) else operator
        if op == "q":
            saved.append(dict(state))
        elif op == "Q" and saved:
            state.update(saved.pop())
        elif op == "Tr" and operands:
            state["mode"] = int(operands[0])
        elif op in ("cs", "g", "rg", "k", "sc", "scn"):
            state["fill"] = _fill(op, operands)

    def piece(text: str, cm: list, tm: list, _font: object, size: float) -> None:
        if not text.strip():
            return
        if _is_hidden(state, cm, tm, size, bounds):
            hidden.append(text)
        else:
            visible.append(text)

    text = page.extract_text(visitor_operand_before=before, visitor_text=piece) or ""
    lines = _clean(text)
    if not hidden:
        return lines
    return _without_hidden(lines, visible, hidden, number, held_back)


def _fill(op: str, operands: list) -> tuple[float, ...]:
    """The fill colour an operator sets, as RGB in 0-1. A colour that can't be read is black,
    so a page is never thinned on a guess."""
    try:
        values = [float(value) for value in operands]
    except (TypeError, ValueError):  # a named or pattern colour
        return (0.0, 0.0, 0.0)
    if op == "cs" or not values:  # a new colour space starts at black
        return (0.0, 0.0, 0.0)
    if len(values) == 1:
        return (values[0],) * 3
    if len(values) == 3:
        return tuple(values)
    if len(values) == 4:
        c, m, y, k = values
        return ((1 - c) * (1 - k), (1 - m) * (1 - k), (1 - y) * (1 - k))
    return (0.0, 0.0, 0.0)


def _is_hidden(state: dict, cm: list, tm: list, size: float, bounds: tuple) -> bool:
    if state["mode"] in _INVISIBLE_MODES or min(state["fill"]) >= _NEAR_WHITE:
        return True
    # The text matrix times the current matrix: how big the text is, and where, on the page.
    a = tm[0] * cm[0] + tm[1] * cm[2]
    b = tm[0] * cm[1] + tm[1] * cm[3]
    c = tm[2] * cm[0] + tm[3] * cm[2]
    d = tm[2] * cm[1] + tm[3] * cm[3]
    x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
    y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
    if abs(size) * math.sqrt(abs(a * d - b * c)) < _MIN_POINTS:
        return True
    left, bottom, right, top = bounds
    return not (left <= x <= right and bottom <= y <= top)


def _squashed(text: str) -> str:
    return re.sub(r"\s+", "", text)


def _without_hidden(
    lines: list[str], visible: list[str], hidden: list[str], page: int, held_back: list[HeldBack]
) -> list[str]:
    seen = _squashed("".join(visible))
    unseen = _squashed("".join(hidden))
    kept: list[str] = []
    for line in lines:
        flat = _squashed(line)
        if flat in seen:
            kept.append(line)
            continue
        if flat in unseen:
            held_back.append(HeldBack(page, line, "hidden"))
            continue
        # Part visible, part hidden: cut the hidden pieces out of the line.
        rest = line
        for fragment in hidden:
            fragment = fragment.strip()
            if len(fragment) >= _MIN_CUT and fragment in rest:
                rest = rest.replace(fragment, " ")
                held_back.append(HeldBack(page, fragment, "hidden"))
        rest = re.sub(r"\s+", " ", rest).strip()
        if rest:
            kept.append(rest)
    return kept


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
