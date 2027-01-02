"""How many model calls run at once, and when a visitor is told Lumira is busy.

specs/004-rag-agent research R13, FR-022, FR-023. At most `rag_parallel` model calls run at
once; the rest wait their turn. A visitor's new question is turned away with the busy line when
`rag_max_waiting` calls are already waiting, or when its wait runs out. A question already being
answered is never turned away halfway: its check call waits its turn like any other.

The bot runs in Starlette's thread pool, so these are threading primitives. A slot is taken for
one model call at a time, never across a reply being streamed, so a visitor who leaves can't
keep one.
"""

import threading
from collections.abc import Iterator
from contextlib import AbstractContextManager, contextmanager

from core.config import Settings


class Busy(Exception):
    """No slot: the waiting room is full, or the wait ran out."""


_lock = threading.Lock()
_parallel: int = Settings.model_fields["rag_parallel"].default
_max_waiting: int = Settings.model_fields["rag_max_waiting"].default
_slots = threading.BoundedSemaphore(_parallel)
_running = 0
_waiting = 0


def configure(parallel: int, max_waiting: int) -> None:
    """Set the limits (at startup, from the settings). Calls already running finish as they are."""
    if parallel < 1 or max_waiting < 0:
        raise ValueError(f"need parallel >= 1 and max_waiting >= 0, not {parallel}, {max_waiting}")
    global _parallel, _max_waiting, _slots
    with _lock:
        _parallel, _max_waiting = parallel, max_waiting
        _slots = threading.BoundedSemaphore(parallel)


def parallel() -> int:
    return _parallel


def max_waiting() -> int:
    return _max_waiting


def running() -> int:
    return _running


def waiting() -> int:
    return _waiting


def admit(timeout: float) -> AbstractContextManager[None]:
    """A slot for a visitor's new question, or Busy at once when the waiting room is full."""
    return _take(timeout, turn_away=True)


def hold(timeout: float) -> AbstractContextManager[None]:
    """A slot that waits its turn however many are waiting; Busy only when the wait runs out."""
    return _take(timeout, turn_away=False)


@contextmanager
def _take(timeout: float, turn_away: bool) -> Iterator[None]:
    global _running, _waiting
    with _lock:
        slots = _slots  # released to the one it came from, even if configure() runs meanwhile
        taken = slots.acquire(blocking=False)
        if not taken:
            if turn_away and _waiting >= _max_waiting:
                raise Busy
            _waiting += 1
    if not taken:
        try:
            taken = slots.acquire(timeout=max(timeout, 0))
        finally:
            with _lock:
                _waiting -= 1
        if not taken:
            raise Busy
    with _lock:
        _running += 1
    try:
        yield
    finally:
        with _lock:
            _running -= 1
        slots.release()
