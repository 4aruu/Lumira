"""Lumira's answering agent: route, remember, gather, answer, prove, check, retry once.

specs/004-rag-agent contracts/modules.md and research R8-R10, R14. bot.py is the doorway: it holds
each visitor's memory and Lumira's personality, and passes the last exchanges in as `turns`.
services/answers.py holds the prompts and the proof. An answer reaches a visitor only as a
`Reply`, after both the proof and the check; anything else is a `Refusal` with its reason.

draft() and confirm() are the two halves of answer(), so the doorway can say a cheer while the
check runs.

US4 (research R12-R13): a visitor's first question about one project is kept once checked, and
the same question is answered from the cache without the model. Each model call takes a slot
(rag/slots.py); a new question that can't get one in time is a `busy` refusal.
"""

import logging
import time
from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path

import httpx

from rag import cache, search, slots, store
from services import answers
from services.answers import LINE_BREAK, MAX_NOTES, Draft, Line, Notes

logger = logging.getLogger(__name__)

DATASET_DIR = Path(__file__).resolve().parents[1] / "Dataset"
# Seconds each step may take (research R14). The model calls are cut off by the client; search
# is local, so it is timed afterwards; the whole question is checked before the check step.
# "queue" is how long a new question waits for a free model before it hears the busy line.
LIMITS = {"search": 2.0, "answer": 20.0, "check": 10.0, "question": 30.0, "queue": 10.0}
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
    busy, or the model's own reading of the message: trick, upset, praise or chat."""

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
    keep_as: tuple[str, int] | None = None  # (project, PDF version) to keep the answer under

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
    *,
    background: bool = False,
) -> Reply | Refusal:
    result = draft(question, project, turns, allowed, background=background)
    return confirm(result) if isinstance(result, Proven) else result


def draft(
    question: str,
    project: str | None,
    turns: list[tuple[str, str]],
    allowed: Callable[[str], bool],
    *,
    follow_up: bool = False,
    background: bool = False,
) -> Reply | Proven | Refusal:
    """Route, look in the cache, gather, gate, answer and prove. Never calls the model when the
    cache has the answer or the gate says no.

    A cached `Reply` is already checked. `follow_up` ("tell me more") is never answered from the
    cache. `background` (preparing answers) waits its turn for the model instead of being busy.
    Raises what the model's client raises for a model that can't be reached.
    """
    started = time.perf_counter()
    try:
        projects = route(question, project, allowed)
        version = None if follow_up else _version_for(project, projects)
        kept = cache.get(*version, question) if version else None
        if kept is not None:
            return kept
        gathered = gather(question, projects)
    except StepTimeout as late:
        logger.warning("step too slow", extra={"fields": {"step": late.step}})
        return Refusal("timeout")
    notes = gathered.notes
    if not gathered.relevant or not notes.lines:
        return Refusal("gate", notes.text)
    try:
        with _slot(background):
            written = answers.best_draft(notes, turns, question, timeout=LIMITS["answer"])
    except slots.Busy:
        logger.info("busy", extra={"fields": {"waiting": slots.waiting()}})
        return Refusal("busy", notes.text)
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
    # Only a first question is kept: later ones were answered with the conversation in view.
    keep_as = version if not turns else None
    return Proven(question, tuple(turns), notes, written, text, started, keep_as)


def confirm(proven: Proven) -> Reply | Refusal:
    """The check, given the cited lines in context (research R10, as measured in US3), then
    the pages."""
    notes = proven.notes
    left = LIMITS["question"] - (time.perf_counter() - proven.started)
    if left < 0:
        logger.warning("step too slow", extra={"fields": {"step": "question"}})
        return Refusal("timeout", notes.text)
    cited = notes.context(proven.draft.lines)
    try:
        with slots.hold(left):  # never busy: this question is already being answered
            holds = answers.holds_up(
                cited, list(proven.turns), proven.question, proven.text, timeout=LIMITS["check"]
            )
    except slots.Busy:
        logger.warning("step too slow", extra={"fields": {"step": "check queue"}})
        return Refusal("timeout", notes.text)
    except httpx.TimeoutException:
        logger.warning("step too slow", extra={"fields": {"step": "check"}})
        return Refusal("timeout", notes.text)
    if not holds:
        return Refusal("check", notes.text)
    project, pages = notes.pages(proven.draft.lines)
    reply = Reply(proven.text, pages, project, checked=True)
    if proven.keep_as:
        cache.put(*proven.keep_as, proven.question, reply)
    return reply


def _slot(background: bool) -> AbstractContextManager[None]:
    if background:
        return slots.hold(LIMITS["question"])
    return slots.admit(LIMITS["queue"])


# ---- Cache -------------------------------------------------------------------------------


def _version_for(project: str | None, projects: list[str]) -> tuple[str, int] | None:
    """What a question about one indexed project is kept under. Answers from several projects,
    from all-projects chat or from a PDF not indexed yet are never kept."""
    if project is None:
        return None
    name = Path(project).name
    if projects != [name]:
        return None
    document_id = version_of(name)
    return (name, document_id) if document_id is not None else None


def version_of(project: str) -> int | None:
    """The id of the project's PDF version that is searched now, if there is one."""
    document = store.active_document(project)
    return document.id if document is not None else None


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
