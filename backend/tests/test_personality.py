"""Lumira's manners: always warm, never repeating itself, and never stating a project fact."""

import re

import pytest

from services import personality
from services.personality import Host, small_talk, topics_in

NOTES = "1. Introduction\nX\n5. Methodology\nX\n6. Technology Stack\nX\n13. Recommendations\nX"


@pytest.fixture
def host():
    return Host()


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("Can you repeat that?", "repeat"),
        ("what did you just say?", "repeat"),
        ("Stop talking!", "stop"),
        ("can you hear me", "hearing"),
        ("Hello, can you hear me?", "hearing"),
        ("test test 1 2 3", "hearing"),
        ("who made you", "identity"),
        ("are you human", "identity"),
        ("How are you?", "wellbeing"),
        ("what can i ask you", "menu"),
        ("im just looking around", "browsing"),
        ("thanks bye", "farewell"),
        ("no thanks", "refusal"),
        ("nope", "refusal"),
        ("yes please", "affirmation"),
    ],
)
def test_booth_chatter_is_recognised(text, kind):
    assert small_talk(text) == kind


@pytest.mark.parametrize(
    "text",
    [
        "Does it stop poachers?",
        "Can it hear a chainsaw?",
        "Who made this?",
        "How are you different from a camera?",
        "why",
        "really?",
        "How was it tested?",
    ],
)
def test_real_questions_are_not_chatter(text):
    assert small_talk(text) is None


@pytest.mark.parametrize("text", ["asdfghjkl", "?!?!", "12345678901234567890", "xkcdq zzzzz", ""])
def test_nonsense_is_spotted(text):
    assert personality.is_nonsense(text)


@pytest.mark.parametrize(
    "text",
    [
        "why",
        "wow thats crazy",
        "you're wrong",
        "stop talking",
        "ESP32?",
        "rhythms",
        "what is HTTPS",
        "yeh kya hai",
        "ഇത് എന്താണ്?",
        "yay",
        "sooooo cool",
    ],
)
def test_real_words_are_not_nonsense(text):
    assert not personality.is_nonsense(text)


def test_a_visitor_hears_every_redirect_before_any_repeats(host):
    topics = topics_in(NOTES)
    count = len(personality.LINES["redirect"])
    said = [host.say("redirect", topics) for _ in range(count * 3)]
    assert count >= 15
    for round_ in range(3):
        lines = personality.LINES["redirect"]
        heard = {
            next(line for line in lines if _matches(line, text))
            for text in said[round_ * count : (round_ + 1) * count]
        }
        assert len(heard) == count
    assert all(first != second for first, second in zip(said, said[1:], strict=False))


def _matches(line, text):
    return re.fullmatch(re.escape(line).replace(re.escape("{topic}"), ".+"), text) is not None


def test_every_redirect_is_polite_and_offers_something_the_pdf_covers(host):
    topics = topics_in(NOTES)
    phrases = [topic.phrase for topic in topics]
    for _ in personality.LINES["redirect"]:
        line = host.say("redirect", topics)
        assert "data set" in line
        assert any(phrase in line for phrase in phrases)
        assert host.offer in [topic.question for topic in topics]
        assert not re.search(r"don't have (that|the|any) info|probably|i think", line, re.I)


def test_topics_come_from_the_headings_in_the_pdf():
    phrases = [topic.phrase for topic in topics_in(NOTES)]
    assert phrases == [
        "what problem it solves",
        "how it works",
        "what it's made with",
        "what's next",
    ]
    assert "what the team learned" in [
        t.phrase for t in topics_in(NOTES + "\n12. Lessons Learned\nX")
    ]


def test_a_pdf_without_headings_still_gets_two_topics():
    assert [t.phrase for t in topics_in("Just some text.")] == [
        "what problem it solves",
        "how it works",
    ]


@pytest.mark.parametrize(
    "text", ["yes", "Yes please!", "sure", "ok", "go ahead", "tell me", "yeah go on"]
)
def test_yes_takes_up_the_offer(host, text):
    host.say("redirect", topics_in(NOTES))
    offer = host.offer
    assert host.take_offer(text) == offer
    assert host.offer is None


@pytest.mark.parametrize("text", ["yes", "go on"])
def test_yes_means_nothing_without_an_offer(host, text):
    assert host.take_offer(text) is None


def test_another_question_withdraws_the_offer(host):
    host.say("redirect", topics_in(NOTES))
    assert host.take_offer("How much does it cost?") is None
    assert host.take_offer("yes") is None


def _dress(host, answer, question, topics):
    return f"{host.opener(answer)} {answer} {host.closer(question, topics)}".strip()


def test_an_answer_is_never_changed_only_dressed(host):
    for _ in range(50):
        text = _dress(host, "It runs on sunlight.", "what powers it", topics_in(NOTES))
        assert "It runs on sunlight." in text


def test_answers_vary_and_never_open_the_same_way_twice_running(host):
    openers = [host.opener("It runs on sunlight.") for _ in range(60)]
    assert "" in openers
    assert len(set(openers)) > 5
    spoken = [opener for opener in openers if opener]
    assert all(first != second for first, second in zip(spoken, spoken[1:], strict=False))


@pytest.mark.parametrize("answer", ["No, it uses an ESP32.", "Actually, it's blue.", "Not yet!"])
def test_a_correction_is_not_opened_with_a_cheer(host, answer):
    assert all(host.opener(answer) == "" for _ in range(30))


def test_lumira_does_not_offer_what_was_just_asked(host):
    topics = topics_in(NOTES)
    for _ in range(60):
        text = host.closer("How does it work?", topics)
        assert "how it works" not in text


def test_no_line_states_a_number_or_a_half_filled_blank(host):
    for kind, lines in personality.LINES.items():
        assert len(set(lines)) == len(lines)
        for line in lines:
            text = line.format(topic="how it works", menu="how it works")
            assert not re.search(r"\d|[{}]", text), (kind, line)


def test_the_busy_line_is_short_kind_and_asks_to_try_again(host):
    lines = personality.LINES["busy"]
    assert len(lines) >= 3
    for line in lines:
        assert len(line.split()) <= 20, line
        assert "again" in line.lower() or "moment" in line.lower(), line
        assert "{" not in line, line  # nothing offered: the visitor can't be answered now
    assert host.say("busy", topics_in(NOTES)) in lines
