"""One visitor message in, Lumira's reply out.

services/answers.py decides what may be said (facts only, from the project's PDF) and
services/personality.py decides how it's said. This module holds each visitor's conversation.
"""

import logging
from collections import OrderedDict, deque
from collections.abc import Iterator
from dataclasses import dataclass, field
from threading import Lock

import httpx

from services import answers, personality
from services.personality import Host

logger = logging.getLogger(__name__)

# Oldest first. Lumira can run for days, so visitors who have moved on are forgotten.
MAX_VISITORS = 500
_visitors: OrderedDict[str, "Visitor"] = OrderedDict()
_visitors_lock = Lock()

_TURNS = 6  # what the model sees of the conversation: the last three exchanges
_MOODS = {"trick", "upset", "praise", "chat"}
_NOT_COVERED = "Sorry, I can't answer that one."
_SOMETHING_NEW = "Tell me something else about it that you haven't told me yet."


@dataclass
class Visitor:
    host: Host = field(default_factory=Host)
    turns: deque[tuple[str, str]] = field(default_factory=lambda: deque(maxlen=_TURNS))
    last_said: str = ""


def _memory_key(session_id: str | None, project: str | None) -> str:
    """
    Memory is scoped to (project, session). A session id alone is chosen by the
    client, so keying on it let a visitor pick the exhibitor's all-projects key
    ("__global__") and read that history. "\\x1f" can't occur in a valid session id
    (models.schemas.SessionId) or a sanitized filename, so neither part can forge
    the other. All-projects chat (exhibitors only) uses the "*" project scope.
    """
    return f"{project or '*'}\x1f{session_id or '__global__'}"


def _visitor(session_id: str | None, project: str | None) -> Visitor:
    key = _memory_key(session_id, project)
    with _visitors_lock:
        visitor = _visitors.setdefault(key, Visitor())
        _visitors.move_to_end(key)
        while len(_visitors) > MAX_VISITORS:
            _visitors.popitem(last=False)
        return visitor


def ask_lumira(
    message: str, project: str | None = None, session_id: str | None = None
) -> Iterator[str]:
    visitor = _visitor(session_id, project)
    said = ""
    try:
        for piece in _reply(message, project, visitor):
            said += piece
            yield piece
        visitor.last_said = said
    # The "ERROR_NOTIFICATION:" prefix makes the browser show a notice instead of chat text.
    except (ConnectionError, httpx.TransportError):
        logger.exception("answer model can't be reached")
        yield "ERROR_NOTIFICATION: Cannot reach the AI model. Make sure Ollama is running."
    except Exception:
        logger.exception("answer failed")
        yield "ERROR_NOTIFICATION: Something went wrong. Please try again."


def _reply(message: str, project: str | None, visitor: Visitor) -> Iterator[str]:
    host = visitor.host
    offered = host.take_offer(message)
    if offered is None:
        kind = personality.small_talk(message)
        if kind is None and personality.is_nonsense(message):
            kind = "nonsense"
        if kind:
            yield _small_talk(kind, project, visitor)
            return

    question = offered or (_SOMETHING_NEW if personality.wants_more(message) else message)
    turns = list(visitor.turns)
    notes = answers.notes_for(project, question)
    topics = personality.topics_in(notes)
    try:
        draft = answers.best_draft(notes, turns, question)
    except answers.Muddled:
        yield host.say("muddled", topics)
        return

    answer = answers.proven(draft, notes, question)
    opener = host.opener(answer) if answer else ""
    if opener:
        yield f"{opener} "  # heard while the answer gets its second look
    if answer and not answers.holds_up(notes, turns, question, answer):
        answer = None

    visitor.turns.append(("user", question))
    visitor.turns.append(("assistant", answer or _NOT_COVERED))
    if answer:
        yield f"{answer} {host.closer(question, topics)}".strip()
    elif opener:
        yield host.say("second_thoughts", topics, question)
    else:
        mood = draft.kind if draft.kind in _MOODS else "redirect"
        yield host.say(mood, topics, question)


def _small_talk(kind: str, project: str | None, visitor: Visitor) -> str:
    if kind == "repeat" and visitor.last_said:
        return visitor.last_said
    if kind == "repeat":
        kind = "nothing_to_repeat"
    # Every line may offer a topic, and the offer has to be one this project's PDF covers.
    topics = personality.topics_in(answers.notes_for(project, "")) if project else []
    return visitor.host.say(kind, topics)
