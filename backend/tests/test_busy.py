"""US4 (T040): a crowd. At most `rag_parallel` model calls at once, and a kind busy line instead
of an endless wait (research R13, FR-022, FR-023)."""

import threading
import time

import pytest

from tests.pdf_maker import filler, make_pdf

NOTES = "1. Introduction\nIt listens for gunshots.\n5. Methodology\nIt uses a microphone."
TRAILER = "SOURCES_METADATA:"


def _wait_until(condition, seconds=5.0):
    deadline = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.01)


@pytest.fixture
def booth(monkeypatch):
    """ask(text, session) -> Lumira's reply. The model writes only when `booth.go` is set, and
    `booth.running` counts the answers being written right now."""
    import bot
    from rag import agent
    from services import answers
    from services.answers import Draft, Line, Notes

    monkeypatch.setattr(bot, "_visitors", type(bot._visitors)())
    notes = Notes([Line("A.pdf", page, text) for page, text in enumerate(NOTES.split("\n"), 1)])
    monkeypatch.setattr(agent, "route", lambda question, project, allowed: [project])
    monkeypatch.setattr(agent, "gather", lambda question, projects: agent.Gathered(notes, True))
    monkeypatch.setattr(agent, "text_of", lambda project: NOTES)
    monkeypatch.setattr(agent, "version_of", lambda project: 1)
    lock = threading.Lock()

    def _write(notes, turns, message, timeout=None):
        with lock:
            ask.calls += 1
            ask.running += 1
            ask.most = max(ask.most, ask.running)
        try:
            assert ask.go.wait(10)
            time.sleep(ask.pause)
            return Draft("answer", (2,), "It listens for gunshots.")
        finally:
            with lock:
                ask.running -= 1

    monkeypatch.setattr(answers, "best_draft", _write)
    monkeypatch.setattr(answers, "holds_up", lambda *args, **kwargs: True)

    def ask(text="what is it", session="s_1_abcdef"):
        return "".join(bot.ask_lumira(text, "A.pdf", session_id=session))

    ask.go, ask.pause, ask.calls, ask.running, ask.most = threading.Event(), 0.0, 0, 0, 0
    return ask


def _in_background(ask, session, text="what is it"):
    replies = []
    thread = threading.Thread(target=lambda: replies.append(ask(text, session)), daemon=True)
    thread.start()
    return thread, replies


def test_a_visitor_beyond_the_waiting_room_hears_the_busy_line_at_once(booth):
    from rag import slots
    from services.personality import LINES

    slots.configure(parallel=1, max_waiting=1)
    first, first_reply = _in_background(booth, "s_1_first1")
    _wait_until(lambda: booth.running == 1)
    second, second_reply = _in_background(booth, "s_1_second")
    _wait_until(lambda: slots.waiting() == 1)

    started = time.monotonic()
    reply = booth(session="s_1_third1")
    assert time.monotonic() - started < 1
    assert reply in LINES["busy"]
    assert TRAILER not in reply
    assert booth.calls == 1  # the third question never reached the model

    booth.go.set()
    first.join(5)
    second.join(5)
    assert all("listens" in reply and TRAILER in reply for reply in first_reply + second_reply)


def test_no_more_model_calls_run_at_once_than_allowed(booth):
    from rag import slots

    slots.configure(parallel=2, max_waiting=10)
    booth.go.set()
    booth.pause = 0.05
    crowd = [_in_background(booth, f"s_1_crowd{n}") for n in range(6)]
    for thread, _ in crowd:
        thread.join(5)
    assert booth.most == 2
    assert all(TRAILER in reply for _, replies in crowd for reply in replies)


def test_a_visitor_who_waits_too_long_hears_the_busy_line(booth, monkeypatch):
    from rag import agent, slots
    from services.personality import LINES

    monkeypatch.setitem(agent.LIMITS, "queue", 0.1)
    slots.configure(parallel=1, max_waiting=5)
    first, _ = _in_background(booth, "s_1_first1")
    _wait_until(lambda: booth.running == 1)
    assert booth(session="s_1_second") in LINES["busy"]
    booth.go.set()
    first.join(5)


def test_a_busy_reply_is_not_remembered(booth):
    import bot
    from rag import slots

    slots.configure(parallel=1, max_waiting=0)
    first, _ = _in_background(booth, "s_1_first1")
    _wait_until(lambda: booth.running == 1)
    booth(session="s_1_second")
    assert not bot._visitor("s_1_second", "A.pdf").turns
    booth.go.set()
    first.join(5)


def test_a_cached_answer_skips_the_queue(booth):
    from rag import slots

    slots.configure(parallel=1, max_waiting=0)
    booth.go.set()
    booth(session="s_1_first1")  # the first question in a conversation is kept
    booth.go.clear()
    first, _ = _in_background(booth, "s_1_busy11", "how does it work")  # holds the one slot
    _wait_until(lambda: booth.running == 1)
    started = time.monotonic()
    reply = booth(session="s_1_second")
    assert time.monotonic() - started < 1
    assert "listens" in reply and TRAILER in reply
    booth.go.set()
    first.join(5)


def test_a_cached_answer_can_open_with_a_cheer_like_any_other(booth, monkeypatch):
    import bot

    booth.go.set()
    booth(session="s_1_first1")  # kept
    monkeypatch.setattr(bot.Host, "opener", lambda self, answer: "Great question!")
    reply = booth(session="s_1_second")
    assert booth.calls == 1  # from the cache
    assert reply.startswith("Great question! It listens for gunshots.")


# ---- The slots themselves ----------------------------------------------------------------


def test_admit_turns_away_only_when_the_waiting_room_is_full():
    from rag import slots

    slots.configure(parallel=1, max_waiting=0)
    with slots.admit(timeout=1), pytest.raises(slots.Busy):
        with slots.admit(timeout=1):
            pass
    with slots.admit(timeout=1):
        pass  # free again


def test_hold_waits_its_turn_and_is_never_turned_away():
    from rag import slots

    slots.configure(parallel=1, max_waiting=0)
    release = threading.Event()

    def _busy():
        with slots.admit(timeout=1):
            release.wait(5)

    holder = threading.Thread(target=_busy, daemon=True)
    holder.start()
    _wait_until(lambda: slots.running() == 1)
    threading.Timer(0.1, release.set).start()
    with slots.hold(timeout=2):
        assert slots.running() == 1
    holder.join(5)


def test_hold_gives_up_after_its_time_limit():
    from rag import slots

    slots.configure(parallel=1, max_waiting=0)
    with slots.admit(timeout=1), pytest.raises(slots.Busy):
        with slots.hold(timeout=0.05):
            pass


def test_the_app_takes_its_limits_from_the_settings(settings_env, monkeypatch, restore_root_logger):
    from core.config import get_settings
    from main import create_app
    from rag import slots

    monkeypatch.setenv("RAG_PARALLEL", "3")
    monkeypatch.setenv("RAG_MAX_WAITING", "5")
    get_settings.cache_clear()
    create_app(get_settings())
    assert (slots.parallel(), slots.max_waiting()) == (3, 5)


# ---- A project that has ended ------------------------------------------------------------


@pytest.mark.parametrize("live", [True, False])
def test_a_cached_answer_is_given_only_while_the_qr_is_live(
    client, migrated_db, isolated_storage, monkeypatch, live
):
    import analytics
    from rag import cache, index, store
    from rag.agent import Reply
    from routes import chat

    pdf = make_pdf(isolated_storage / "P.pdf", [["P: A Project", "1. Intro", *filler("p", 4)]])
    index.index_pdf(pdf)
    document_id = store.active_document("P.pdf").id
    cache.put("P.pdf", document_id, "What does it do?", Reply("Cached answer.", [1], "P.pdf", True))
    monkeypatch.setattr(chat, "_is_qr_active", lambda project: live)
    monkeypatch.setattr(analytics, "log_message", lambda *args, **kwargs: None)

    response = client.post(
        "/api/chat",
        json={"message": "What does it do?", "session_id": "s_1_abcdef", "active_file": "P.pdf"},
    )
    if live:
        assert response.status_code == 200
        assert "Cached answer." in response.text
    else:
        assert response.status_code == 403
        assert "Cached answer." not in response.text
