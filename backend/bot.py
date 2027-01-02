"""One visitor message in, Lumira's reply out: the doorway to the agent.

rag/agent.py decides what may be said (facts only, checked, with pages) and
services/personality.py decides how it's said. This module holds each visitor's conversation,
and ends a checked answer with its pages for the screen (contracts/http.md).
"""

import json
import logging
from collections import OrderedDict, deque
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from threading import Lock

import httpx

from rag import agent
from services import personality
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
PAGES = "SOURCES_METADATA:"  # the browser shows what follows as pages and never speaks it
_STOPPED = {"muddled", "timeout"}  # the model let us down: nothing to remember


def _nowhere_else(project: str) -> bool:
    return False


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
    message: str,
    project: str | None = None,
    session_id: str | None = None,
    allowed: Callable[[str], bool] | None = None,
) -> Iterator[str]:
    """`allowed` says which other projects this caller may be answered from (FR-010); by
    default, none."""
    visitor = _visitor(session_id, project)
    said = ""
    try:
        for piece in _reply(message, project, visitor, allowed or _nowhere_else):
            if not piece.startswith(f"\n{PAGES}"):
                said += piece
            yield piece
        visitor.last_said = said
    # Any failure is a polite line for the visitor (FR-016); the exhibitor has the log and
    # /api/ready. Nothing is remembered from a reply that broke.
    except (ConnectionError, httpx.TransportError):
        logger.exception("answer model can't be reached")
        yield visitor.host.say("muddled", [])
    except Exception:
        logger.exception("answer failed")
        yield visitor.host.say("muddled", [])


def _reply(
    message: str, project: str | None, visitor: Visitor, allowed: Callable[[str], bool]
) -> Iterator[str]:
    host = visitor.host
    offered = host.take_offer(message)
    if offered is None:
        kind = personality.small_talk(message)
        if kind is None and personality.is_nonsense(message):
            kind = "nonsense"
        if kind:
            yield _small_talk(kind, project, visitor)
            return

    follow_up = offered is None and personality.wants_more(message)
    question = offered or (_SOMETHING_NEW if follow_up else message)
    drafted = agent.draft(question, project, list(visitor.turns), allowed, follow_up=follow_up)
    if isinstance(drafted, agent.Refusal) and drafted.reason == "busy":
        yield host.say("busy", [])  # nothing remembered: the visitor will ask again
        return
    # A cached answer read nothing this time; its offers come from the whole PDF.
    read = agent.text_of(project) if isinstance(drafted, agent.Reply) else drafted.gathered_text
    topics = personality.topics_in(read)
    if isinstance(drafted, agent.Refusal) and drafted.reason in _STOPPED:
        yield host.say("muddled", topics)
        return

    # Cached answers get a cheer too, so Lumira sounds the same however the answer was found.
    answered = isinstance(drafted, (agent.Proven, agent.Reply))
    opener = host.opener(drafted.text) if answered else ""
    if opener:
        yield f"{opener} "  # heard while the answer gets its second look
    result = agent.confirm(drafted) if isinstance(drafted, agent.Proven) else drafted

    visitor.turns.append(("user", question))
    if isinstance(result, agent.Reply):
        visitor.turns.append(("assistant", result.text))
        yield f"{result.text} {host.closer(question, topics)}".strip()
        pages = {"project": result.project, "pages": result.pages}
        yield f"\n{PAGES}{json.dumps(pages, separators=(',', ':'))}"
        return
    visitor.turns.append(("assistant", _NOT_COVERED))
    if opener:
        yield host.say("second_thoughts", topics, question)
    elif result.reason in _STOPPED:
        yield host.say("muddled", topics)
    else:
        mood = result.reason if result.reason in _MOODS else "redirect"
        yield host.say(mood, topics, question)


def _small_talk(kind: str, project: str | None, visitor: Visitor) -> str:
    if kind == "repeat" and visitor.last_said:
        return visitor.last_said
    if kind == "repeat":
        kind = "nothing_to_repeat"
    # Every line may offer a topic, and the offer has to be one this project's PDF covers.
    topics = personality.topics_in(agent.text_of(project)) if project else []
    return visitor.host.say(kind, topics)
