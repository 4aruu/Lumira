"""Checked answers kept for reuse, and answers prepared ahead for the suggested questions.

specs/004-rag-agent research R12, FR-020, FR-021. An answer is kept under its project, the id of
the PDF version it came from, and the question with case, punctuation and spacing ignored. A new
version has a new id, so an old answer can never be given for it; a new version or a deleted
project also drops the project's answers at once. Only the agent decides what may be kept (no
follow-ups, nothing from mid-conversation); this module keeps only checked replies.

Kept in memory only: preparing at every start takes seconds, so storing buys nothing.
"""

import logging
import queue
import re
import threading
from collections import OrderedDict
from typing import TYPE_CHECKING

from rag import store
from services import personality

if TYPE_CHECKING:
    from rag.agent import Reply

logger = logging.getLogger(__name__)

MAX_ENTRIES = 512

_Key = tuple[str, int, str]
_entries: OrderedDict[_Key, "Reply"] = OrderedDict()
_lock = threading.Lock()


def normalised(question: str) -> str:
    """Lowercase, no punctuation, single spaces: "How, does it WORK?!" -> "how does it work"."""
    return " ".join(re.sub(r"[^\w\s]", "", question.lower()).split())


def get(project: str, document_id: int, question: str) -> "Reply | None":
    key = (project, document_id, normalised(question))
    with _lock:
        reply = _entries.get(key)
        if reply is not None:
            _entries.move_to_end(key)
        return reply


def put(project: str, document_id: int, question: str, reply: "Reply") -> None:
    if not reply.checked:
        return
    key = (project, document_id, normalised(question))
    with _lock:
        _entries[key] = reply
        _entries.move_to_end(key)
        while len(_entries) > MAX_ENTRIES:
            _entries.popitem(last=False)


def evict(project: str) -> None:
    with _lock:
        for key in [key for key in _entries if key[0] == project]:
            del _entries[key]


def clear() -> None:
    with _lock:
        _entries.clear()


# ---- Prepared answers --------------------------------------------------------------------


def _nowhere_else(project: str) -> bool:
    return False


def prepare(project: str) -> None:
    """Answer the project's suggested questions now and keep the checked answers.

    Asked as a visitor's first question, about this project only, waiting its turn for the model
    rather than being turned away as busy. A failure is logged: the question is simply answered
    when a visitor asks it.
    """
    from rag import agent  # agent reads the cache, so it can't be imported at the top

    document = store.active_document(project)
    if document is None:
        return
    for topic in personality.topics_in(agent.text_of(project)):
        if get(project, document.id, topic.question) is not None:
            continue
        try:
            result = agent.answer(topic.question, project, [], _nowhere_else, background=True)
        except Exception:
            logger.exception("prepare failed", extra={"fields": {"project": project}})
            return
        if isinstance(result, agent.Reply):
            put(project, document.id, topic.question, result)


_waiting: "queue.Queue[str]" = queue.Queue()
_queued: set[str] = set()
_worker: threading.Thread | None = None
_worker_lock = threading.Lock()


def prepare_soon(project: str) -> None:
    """Queue a project for preparing on the one background thread; a project already queued
    isn't queued twice."""
    global _worker
    with _worker_lock:
        if project in _queued:
            return
        _queued.add(project)
        _waiting.put(project)
        if _worker is None or not _worker.is_alive():
            _worker = threading.Thread(target=_prepare_forever, name="prepare", daemon=True)
            _worker.start()


def _prepare_forever() -> None:
    while True:
        project = _waiting.get()
        with _worker_lock:
            _queued.discard(project)
        try:
            prepare(project)
        except Exception:
            logger.exception("prepare failed", extra={"fields": {"project": project}})
