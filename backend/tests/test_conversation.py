"""Whole conversations through ask_lumira, with the answer model's replies scripted."""

import json

import pytest

NOTES = "1. Introduction\nIt listens for gunshots.\n5. Methodology\nIt uses a microphone."
TRAILER = "SOURCES_METADATA:"


@pytest.fixture
def lumira(monkeypatch):
    """say(text) -> Lumira's reply; say.model queues what the model writes; say.asked records it."""
    import bot
    from rag import agent
    from services import answers
    from services.answers import Draft, Line, Notes

    monkeypatch.setattr(bot, "_visitors", type(bot._visitors)())
    # Line 2 ("It listens for gunshots.") is on page 2; the gate always lets it through.
    notes = Notes([Line("A.pdf", page, text) for page, text in enumerate(NOTES.split("\n"), 1)])
    monkeypatch.setattr(agent, "route", lambda question, project, allowed: [project])
    monkeypatch.setattr(agent, "gather", lambda question, projects: agent.Gathered(notes, True))
    monkeypatch.setattr(agent, "text_of", lambda project: NOTES)
    monkeypatch.setattr(agent, "version_of", lambda project: None)  # no index, so no cache
    queue, asked = [], []

    def _write(notes, turns, message, timeout=None):
        asked.append((message, list(turns)))
        draft = queue.pop(0) if queue else Draft("missing", (), "")
        if isinstance(draft, Exception):
            raise draft
        return draft

    monkeypatch.setattr(answers, "best_draft", _write)
    monkeypatch.setattr(answers, "holds_up", lambda *args, **kwargs: say.holds_up)

    def say(text, project="A.pdf", session="s_1_abcdef"):
        return "".join(bot.ask_lumira(text, project, session_id=session))

    say.model, say.asked, say.holds_up = queue, asked, True
    say.answer = lambda reply: queue.append(Draft("answer", (2,), reply))
    say.kind = lambda kind: queue.append(Draft(kind, (), ""))
    return say


def test_a_proven_answer_is_given(lumira):
    lumira.answer("It listens for gunshots.")
    assert "It listens for gunshots." in lumira("what is it")


def test_an_unproven_answer_becomes_a_polite_redirect(lumira):
    lumira.answer("It won 12 awards.")
    reply = lumira("any awards?")
    assert "12" not in reply
    assert "data set" in reply


def test_an_answer_that_fails_the_second_look_is_never_said(lumira):
    lumira.holds_up = False
    for _ in range(20):
        lumira.answer("It listens for gunshots.")
        reply = lumira("what is it")
        assert "listens" not in reply
        assert "data set" in reply
    lumira("why?")
    assert "listens" not in str(lumira.asked[-1][1])


def test_a_cheer_is_said_before_the_second_look(lumira, monkeypatch):
    import bot

    lumira.answer("It listens for gunshots.")
    monkeypatch.setattr(bot.Host, "opener", lambda self, answer: "Great question!")
    pieces = bot.ask_lumira("what is it", "A.pdf", session_id="s_1_abcdef")
    assert next(pieces).strip() == "Great question!"
    assert "listens" in "".join(pieces)


def test_small_talk_never_reaches_the_model(lumira):
    lumira("hi")
    assert lumira.asked == []


def test_yes_gets_the_explanation_that_was_offered(lumira):
    lumira("what's the weather like")
    lumira.answer("It listens for gunshots.")
    assert "It listens for gunshots." in lumira("yes please")
    assert lumira.asked[-1][0] in {"What problem does it solve?", "How does it work?"}


def test_tell_me_more_asks_for_something_new(lumira):
    lumira.answer("It listens for gunshots.")
    lumira("what is it")
    import bot

    bot._visitor("s_1_abcdef", "A.pdf").host.offer = None
    lumira("tell me more")
    assert "haven't" in lumira.asked[-1][0]


def test_why_is_asked_with_what_was_just_said(lumira):
    lumira.answer("It listens for gunshots.")
    lumira("what is it")
    lumira("why?")
    message, turns = lumira.asked[-1]
    assert message == "why?"
    assert turns == [("user", "what is it"), ("assistant", "It listens for gunshots.")]


def test_say_that_again_repeats_the_last_answer(lumira):
    lumira.answer("It listens for gunshots.")
    lumira("what is it")
    assert "It listens for gunshots." in lumira("can you repeat that?")
    assert len(lumira.asked) == 1


def test_say_that_again_repeats_a_redirect_too(lumira):
    redirect = lumira("what's the weather like")
    assert redirect in lumira("can you repeat that?")
    assert redirect in lumira("say that again")


def test_say_that_again_with_nothing_said_yet(lumira):
    assert lumira("can you repeat that?")


def test_memory_holds_only_what_was_proven(lumira):
    lumira.answer("It won 12 awards.")
    lumira("any awards?")
    lumira("why?")
    assert "12" not in str(lumira.asked[-1][1])


@pytest.mark.parametrize("kind", ["trick", "upset", "praise", "chat"])
def test_every_mood_gets_a_kind_line(lumira, kind):
    from services import personality

    lumira.kind(kind)
    reply = lumira("blah blah")
    assert any(line.split("{")[0][:12] == reply[:12] for line in personality.LINES[kind])


def test_nonsense_never_reaches_the_model(lumira):
    assert lumira("asdfghjkl")
    assert lumira.asked == []


def test_a_muddled_model_is_handled_politely(lumira):
    from services.answers import Muddled

    lumira.model.append(Muddled())
    reply = lumira("what is it")
    assert reply and "ERROR_NOTIFICATION" not in reply


@pytest.mark.parametrize("problem", [ConnectionError("off"), RuntimeError("boom")])
def test_a_broken_model_gets_a_polite_line(lumira, problem, caplog):
    # FR-016 and T033: any failure is the personality's polite line, never error text; the
    # exhibitor finds it in the log and on /api/ready.
    from services import personality

    lumira.model.append(problem)
    reply = lumira("what is it")
    assert reply in personality.LINES["muddled"]
    assert "boom" not in reply
    assert "answer" in caplog.text


def test_visitors_do_not_share_a_conversation(lumira):
    lumira.answer("It listens for gunshots.")
    lumira("what is it", session="s_1_aaaaaa")
    lumira("why?", session="s_2_bbbbbb")
    lumira("why?", project="B.pdf", session="s_1_aaaaaa")
    assert [turns for _, turns in lumira.asked[1:]] == [[], []]


def test_old_visitors_are_forgotten(lumira, monkeypatch):
    import bot

    monkeypatch.setattr(bot, "MAX_VISITORS", 3)
    for number in range(10):
        lumira("what is it", session=f"s_{number}_abcdef")
    assert len(bot._visitors) == 3


def test_visitors_words_stay_out_of_the_log(lumira, caplog, capsys):
    import logging

    caplog.set_level(logging.DEBUG)
    lumira("my secret question")
    assert "secret" not in caplog.text + json.dumps(capsys.readouterr())


# ---- Pages, after a checked answer only (contracts/http.md) --------------------------------


def test_a_checked_answer_ends_with_its_pages(lumira):
    lumira.answer("It listens for gunshots.")
    reply = lumira("what is it")
    text, trailer = reply.split(TRAILER)
    assert "It listens for gunshots." in text
    assert text.endswith("\n")
    assert json.loads(trailer) == {"project": "A.pdf", "pages": [2]}


def test_the_pages_come_last_and_alone(lumira):
    import bot

    lumira.answer("It listens for gunshots.")
    pieces = list(bot.ask_lumira("what is it", "A.pdf", session_id="s_1_abcdef"))
    assert pieces[-1].startswith(f"\n{TRAILER}")
    assert all(TRAILER not in piece for piece in pieces[:-1])


def test_repeating_an_answer_does_not_repeat_its_pages(lumira):
    lumira.answer("It listens for gunshots.")
    lumira("what is it")
    again = lumira("can you repeat that?")
    assert "It listens for gunshots." in again and TRAILER not in again


@pytest.mark.parametrize("kind", ["missing", "trick", "upset", "praise", "chat"])
def test_a_refusal_has_no_pages(lumira, kind):
    lumira.kind(kind)
    assert TRAILER not in lumira("blah blah")


def test_a_failed_second_look_has_no_pages(lumira):
    lumira.holds_up = False
    lumira.answer("It listens for gunshots.")
    assert TRAILER not in lumira("what is it")


def test_small_talk_and_nonsense_have_no_pages(lumira):
    assert TRAILER not in lumira("hi") + lumira("asdfghjkl")


def test_a_broken_model_has_no_pages(lumira):
    lumira.model.append(ConnectionError("off"))
    assert TRAILER not in lumira("what is it")


def test_a_timeout_is_a_polite_line(lumira):
    import httpx

    lumira.model.append(httpx.ReadTimeout("slow"))
    reply = lumira("what is it")
    assert reply and "ERROR_NOTIFICATION" not in reply and TRAILER not in reply


def test_the_visitors_allowed_projects_reach_the_agent(lumira, monkeypatch):
    import bot
    from rag import agent

    seen = []
    monkeypatch.setattr(
        agent,
        "route",
        lambda question, project, allowed: seen.append(allowed("B.pdf")) or [project],
    )
    "".join(bot.ask_lumira("what is it", "A.pdf", "s_1_abcdef", allowed=lambda p: p == "B.pdf"))
    "".join(bot.ask_lumira("what is it", "A.pdf", "s_1_abcdef"))
    assert seen == [True, False]  # nothing else may be searched unless the route says so
