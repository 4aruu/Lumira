"""Lumira's answering agent: route, remember, gather, answer, prove, check, retry once.

specs/004-rag-agent contracts/modules.md and research R8-R10, R14. bot.py is the doorway: it holds
each visitor's memory and Lumira's personality, and passes the last exchanges in as `turns`.
services/answers.py holds the prompts and the proof. An answer reaches a visitor only as a
`Reply`, after both the proof and the check; anything else is a `Refusal` with its reason.

draft() and confirm() are the two halves of answer(), so the doorway can say a cheer while the
check runs.
"""

import logging
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import httpx

from rag import search, store
from services import answers
from services.answers import LINE_BREAK, MAX_NOTES, Draft, Line, Notes

logger = logging.getLogger(__name__)

DATASET_DIR = Path(__file__).resolve().parents[1] / "Dataset"
# Seconds each step may take (research R14). The model calls are cut off by the client; search
# is local, so it is timed afterwards; the whole question is checked before the check step.
LIMITS = {"search": 2.0, "answer": 20.0, "check": 10.0, "question": 30.0}
SEARCH_K = 8  # passages gathered when a PDF is too long to give whole (research R9)


@dataclass(frozen=True)
class Reply:
    text: str
    pages: list[int]
    project: str | None
    checked: bool


@dataclass(frozen=True)
class Refusal:
    """Why there is no answer. `reason` is one of gate, missing, proof, check, muddled, timeout,
    or the model's own reading of the message: trick, upset, praise or chat."""

    reason: str
    gathered_text: str = ""  # what was read, so the doorway can offer topics from it


@dataclass(frozen=True)
class Gathered:
    notes: Notes
    relevant: bool  # the relevance gate (FR-018)


@dataclass(frozen=True)
class Proven:
    """A reply that passed the proof and still awaits the check."""

    question: str
    turns: tuple[tuple[str, str], ...]
    notes: Notes
    draft: Draft
    text: str
    started: float

    @property
    def gathered_text(self) -> str:
        return self.notes.text


class StepTimeout(Exception):
    def __init__(self, step: str) -> None:
        super().__init__(f"{step} took longer than {LIMITS[step]} s")
        self.step = step


def answer(
    question: str,
    project: str | None,
    turns: list[tuple[str, str]],
    allowed: Callable[[str], bool],
) -> Reply | Refusal:
    result = draft(question, project, turns, allowed)
    return confirm(result) if isinstance(result, Proven) else result


def draft(
    question: str,
    project: str | None,
    turns: list[tuple[str, str]],
    allowed: Callable[[str], bool],
) -> Proven | Refusal:
    """Route, gather, gate, answer and prove. Never calls the model when the gate says no.

    Raises what the model's client raises for a model that can't be reached.
    """
    started = time.perf_counter()
    try:
        gathered = gather(question, route(question, project, allowed))
    except StepTimeout as late:
        logger.warning("step too slow", extra={"fields": {"step": late.step}})
        return Refusal("timeout")
    notes = gathered.notes
    if not gathered.relevant or not notes.lines:
        return Refusal("gate", notes.text)
    try:
        written = answers.best_draft(notes, turns, question, timeout=LIMITS["answer"])
    except answers.Muddled:
        return Refusal("muddled", notes.text)
    except httpx.TimeoutException:
        logger.warning("step too slow", extra={"fields": {"step": "answer"}})
        return Refusal("timeout", notes.text)
    if written.kind != "answer":
        return Refusal(written.kind, notes.text)
    text = answers.proven(written, notes, question)
    if text is None:
        return Refusal("proof", notes.text)
    return Proven(question, tuple(turns), notes, written, text, started)


def confirm(proven: Proven) -> Reply | Refusal:
    """The check, given the cited lines in context (research R10, as measured in US3), then
    the pages."""
    notes = proven.notes
    if time.perf_counter() - proven.started > LIMITS["question"]:
        logger.warning("step too slow", extra={"fields": {"step": "question"}})
        return Refusal("timeout", notes.text)
    cited = notes.context(proven.draft.lines)
    try:
        holds = answers.holds_up(
            cited, list(proven.turns), proven.question, proven.text, timeout=LIMITS["check"]
        )
    except httpx.TimeoutException:
        logger.warning("step too slow", extra={"fields": {"step": "check"}})
        return Refusal("timeout", notes.text)
    if not holds:
        return Refusal("check", notes.text)
    project, pages = notes.pages(proven.draft.lines)
    return Reply(proven.text, pages, project, checked=True)


# ---- Route -------------------------------------------------------------------------------


def route(question: str, project: str | None, allowed: Callable[[str], bool]) -> list[str]:
    """The current project, plus any other the question names that the visitor may see."""
    current = Path(project).name if project else None
    return search.route_projects(question, current, allowed)


# ---- Gather ------------------------------------------------------------------------------


def gather(question: str, projects: Sequence[str]) -> Gathered:
    """One project's whole PDF if it fits, else the best passages in the PDFs' order.

    The search runs either way, for the gate. A project not indexed yet has no passages to
    judge by, so it is read whole and not gated (research R9).
    """
    projects = list(dict.fromkeys(Path(project).name for project in projects))
    hits = _search(question, projects)
    indexed = any(store.active_document(project) is not None for project in projects)
    relevant = search.relevant(hits) if indexed else True
    if len(projects) == 1:
        whole = _whole(projects[0])
        if whole and len(LINE_BREAK.join(text for _, text in whole)) <= MAX_NOTES:
            return Gathered(
                Notes([Line(projects[0], page, text) for page, text in whole]), relevant
            )
    return Gathered(Notes(_lines_of_hits(hits)), relevant)


def text_of(project: str) -> str:
    """A project's whole PDF as plain text, or "" if it can't be read (for suggested topics)."""
    return LINE_BREAK.join(text for _, text in _whole(Path(project).name))


def _search(question: str, projects: list[str]) -> list[search.Hit]:
    began = time.perf_counter()
    hits = search.search(question, projects, k=SEARCH_K)
    if time.perf_counter() - began > LIMITS["search"]:
        raise StepTimeout("search")
    return hits


def _whole(name: str) -> list[tuple[int, str]]:
    try:
        return store.lines_of(name, DATASET_DIR / name)
    except Exception:
        logger.exception("project PDF could not be read; using search instead")
        return []


def _lines_of_hits(hits: list[search.Hit]) -> list[Line]:
    """The passages' lines in the PDFs' order. Neighbouring passages share a line of overlap,
    which is kept once; a passage that doesn't follow on from the last starts a new block."""
    rows = sorted(
        store.passages([hit.passage_id for hit in hits]), key=lambda r: (r.project, r.ord)
    )
    lines: list[Line] = []
    last_place = None  # (project, ord) of the passage before
    size = 0
    for row in rows:
        follows = last_place == (row.project, row.ord - 1)
        last_place = (row.project, row.ord)
        for position, (page, text) in enumerate(row.lines):
            first = position == 0
            if first and follows and (lines[-1].page, lines[-1].text) == (page, text):
                continue  # the overlap line, already given
            size += len(text) + len(LINE_BREAK)
            if size > MAX_NOTES:
                return lines
            lines.append(Line(row.project, page, text, starts_passage=first and not follows))
    return lines
