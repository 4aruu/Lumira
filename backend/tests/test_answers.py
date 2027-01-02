"""Nothing reaches a visitor unless the project's own PDF backs it up."""

import pytest

from services import answers
from services.answers import Draft, Line, Notes, proven

TEXT = """GUARD listens for gunshots with an INMP441 microphone and an ESP32. Accuracy is 94.5%.
It fires at a score of 0.90. A setup costs 3,450 INR. Guided by Dr. Ann Roy. Range is approximately
500 m. Licensing is free."""


def _notes(text, project="A.pdf"):
    return Notes([Line(project, page, line) for page, line in enumerate(text.splitlines(), 1)])


NOTES = _notes(TEXT)


def _draft(reply, lines=(1,), kind="answer"):
    return Draft(kind=kind, lines=tuple(lines), reply=reply)


@pytest.mark.parametrize(
    "reply",
    [
        "It listens for gunshots.",
        "It's 94.5% accurate!",
        "It costs 3450 INR.",
        "It fires at a score of 0.9, or 90%.",
        "The ESP32's job is listening.",
        "Dr. Ann Roy guided it.",
        "It's about 95% accurate.",  # rounded, and says so
        "Microphones do the listening.",  # an ordinary word, in another form than the notes'
        "The data comes from a microphone.",
        "That's right. I'd say GUARD listens well.",
    ],
)
def test_an_answer_backed_by_the_pdf_is_kept_whole(reply):
    assert proven(_draft(reply), NOTES, "what is it") == reply


@pytest.mark.parametrize(
    "reply",
    [
        "It's 99% accurate.",  # number
        "It's 95% accurate.",  # rounded without saying so
        "It's about 99% accurate.",
        "It listens for two minutes.",  # a length of time the notes never give
        "It was built by Edge Labs.",  # name
        "We use a Raspberry Pi.",
        "It has a GPS chip.",  # acronym
        "Microsoft sponsors it.",  # name at the start of a sentence
        "The notes don't say.",
        "My data doesn't mention that.",
        "The exact range isn't listed yet.",
        "It costs 3,450 INR, but the specific shops aren't mentioned.",
        "",
    ],
)
def test_a_sentence_the_pdf_does_not_back_up_is_dropped(reply):
    assert proven(_draft(reply), NOTES, "tell me") is None


def test_only_the_unproven_sentence_is_dropped():
    reply = "It listens for gunshots. It has won 3 awards. A setup costs 3,450 INR."
    assert proven(_draft(reply), NOTES, "q") == "It listens for gunshots. A setup costs 3,450 INR."


@pytest.mark.parametrize("lines", [(), (0,), (4,), (99,), (1, 99), (-1,)])
def test_an_answer_must_cite_lines_that_exist(lines):
    assert proven(_draft("It listens for gunshots.", lines=lines), NOTES, "q") is None


def test_an_answer_may_cite_several_lines():
    assert proven(_draft("It listens.", lines=(1, 3)), NOTES, "q") == "It listens."


def test_correcting_a_visitor_may_repeat_their_mistake():
    question = "you use a Raspberry Pi and it's 99% accurate right?"
    reply = "No, it's an ESP32, not a Raspberry Pi."
    assert proven(_draft(reply), NOTES, question) == reply
    assert proven(_draft("Yes, it uses a Raspberry Pi."), NOTES, question) is None
    assert proven(_draft("Yes, it's 99% accurate."), NOTES, question) is None


@pytest.mark.parametrize(
    "question",
    [
        "does it work with drones",
        "Can it do my homework?",
        "is it patented",
        "so did a doctor approve it",
        "can i buy one",
        "is it government approved",  # only "approximately" is in the notes
    ],
)
def test_yes_or_no_about_something_the_pdf_never_mentions_is_refused(question):
    assert proven(_draft("No, it listens for gunshots."), NOTES, question) is None


@pytest.mark.parametrize(
    "question",
    [
        "does it have a microphone",
        "can it hear gunshots",
        "is it accurate",
        "is that good?",  # about what was just said
        "can you explain that again",
        "what about drones",  # not a yes or no
        "it uses drones, right?",  # a mistake to correct
        "does it use drones or a microphone",
        "do you pay for licences",
    ],
)
def test_other_questions_are_not(question):
    assert proven(_draft("No, it listens for gunshots."), NOTES, question)


def test_long_answers_are_cut_short():
    reply = " ".join(["It listens."] * 9)
    assert proven(_draft(reply), NOTES, "q") == " ".join(["It listens."] * answers.MAX_SENTENCES)


@pytest.mark.parametrize("kind", ["missing", "trick", "upset", "praise", "chat"])
def test_only_an_answer_can_be_spoken(kind):
    assert proven(_draft("It listens.", kind=kind), NOTES, "q") is None


# --- the notes ----------------------------------------------------------------------------


def _two_lines():
    return Notes([Line("A.pdf", 1, "First line"), Line("A.pdf", 2, "second line")])


def test_the_notes_keep_the_pdfs_line_layout():
    # The answer model quotes the PDF more faithfully when lines end " \n" as pypdf gives
    # them; joined with a bare "\n" it paraphrases (specs/004-rag-agent verification.md, US1).
    assert _two_lines().text == "First line \nsecond line"


def test_the_model_sees_the_lines_numbered():
    assert _two_lines().numbered == "L1 First line \nL2 second line"


def test_cited_lines_give_their_words_and_pages():
    notes = _two_lines()
    assert notes.cited((2, 1)) == "First line \nsecond line"
    assert notes.pages((2, 1, 2)) == ("A.pdf", [1, 2])
    assert notes.exist((1, 2)) and not notes.exist((3,)) and not notes.exist(())


def _lines(*texts, project="A.pdf"):
    return Notes([Line(project, 1, text) for text in texts])


def test_the_check_reads_cited_lines_with_their_neighbours():
    notes = _lines(*(f"line {n}" for n in range(1, 11)))
    assert notes.context((5,), around=1) == "line 4 \nline 5 \nline 6"
    assert notes.context((1, 10), around=1) == "line 1 \nline 2 \n\nline 9 \nline 10"


def test_the_check_reads_the_heading_a_cited_line_sits_under():
    notes = _lines("Title", "13. Recommendations", *(f"Plan number {n} is long." for n in range(8)))
    context = notes.context((10,), around=1)
    assert context.startswith("13. Recommendations \n\n")
    assert "Plan number 7" in context and "Plan number 3" not in context


def test_the_check_never_mixes_in_another_projects_lines():
    notes = Notes([Line("A.pdf", 1, "a one"), Line("B.pdf", 1, "b one"), Line("B.pdf", 1, "b two")])
    assert notes.context((2,), around=1) == "b one \nb two"


def test_separate_passages_are_kept_apart():
    notes = Notes([Line("A.pdf", 1, "one"), Line("A.pdf", 4, "four", starts_passage=True)])
    assert notes.numbered == "L1 one \n\nL2 four"


def test_several_projects_are_labelled():
    notes = Notes([Line("dir/A.pdf", 1, "one"), Line("B.pdf", 2, "two", starts_passage=True)])
    assert notes.numbered == "[A] \nL1 one \n\n[B] \nL2 two"
    assert notes.pages((2,)) == ("B.pdf", [2])


def test_the_pages_belong_to_the_first_cited_project():
    notes = Notes([Line("A.pdf", 1, "one"), Line("B.pdf", 2, "two"), Line("A.pdf", 3, "three")])
    assert notes.pages((1, 2, 3)) == ("A.pdf", [1, 3])


# --- asking the model ---------------------------------------------------------------------


@pytest.fixture
def ollama_says(monkeypatch):
    from services import answer_model
    from tests.fake_ollama import fake_ollama

    with fake_ollama([answer_model.MODEL]) as server:
        monkeypatch.setenv("OLLAMA_HOST", f"127.0.0.1:{server.port}")
        yield server


def test_the_model_is_asked_with_the_whole_conversation(ollama_says):
    from services import answer_model

    ollama_says.replies = ['{"lines": [1], "kind": "answer", "reply": "b"}']
    turns = [("user", "hello?"), ("assistant", "It listens.")]
    assert answers.write(NOTES, turns, "why?") == Draft("answer", (1,), "b")

    [request] = ollama_says.chat_requests
    assert request["model"] == answer_model.MODEL
    assert request["keep_alive"] == answer_model.KEEP_ALIVE
    assert request["options"]["num_ctx"] == answer_model.CONTEXT_TOKENS
    assert request["think"] is False
    roles = [message["role"] for message in request["messages"]]
    assert roles == ["system", "user", "assistant", "user"]
    assert NOTES.numbered in request["messages"][0]["content"]
    assert request["messages"][-1]["content"] == "why?"


@pytest.mark.parametrize(
    "bad",
    [
        "not json",
        "{}",
        '{"lines": "1", "kind": "answer", "reply": "x"}',
        '{"lines": [1.5], "kind": "answer", "reply": "x"}',
        '{"lines": [true], "kind": "answer", "reply": "x"}',
        '{"lines": [1], "kind": "maybe", "reply": "x"}',
        500,
    ],
)
def test_a_muddled_model_gets_one_more_try(ollama_says, bad):
    ollama_says.replies = [bad, '{"lines": [], "kind": "missing", "reply": ""}']
    assert answers.write(NOTES, [], "q").kind == "missing"


@pytest.mark.parametrize("bad", ["not json", 500])
def test_a_model_that_stays_muddled_is_an_error(ollama_says, bad):
    ollama_says.replies = [bad, bad]
    with pytest.raises(answers.Muddled):
        answers.write(NOTES, [], "q")


# --- a second look ------------------------------------------------------------------------


@pytest.mark.parametrize(("verdict", "kept"), [("supported", True), ("unsupported", False)])
def test_the_reply_is_checked_against_the_notes_again(ollama_says, verdict, kept):
    ollama_says.replies = [f'{{"evidence": "a", "doubt": "b", "verdict": "{verdict}"}}']
    assert answers.holds_up(TEXT, [("user", "hi?")], "why?", "It listens.") is kept
    [request] = ollama_says.chat_requests
    asked = request["messages"][-1]["content"]
    assert "hi?" in asked and "why?" in asked and "It listens." in asked
    assert TEXT in request["messages"][0]["content"]


def test_a_reply_with_no_evidence_does_not_hold_up(ollama_says):
    ollama_says.replies = ['{"evidence": "None.", "doubt": "none", "verdict": "supported"}']
    assert answers.holds_up(TEXT, [], "why?", "It listens.") is False


@pytest.mark.parametrize("bad", ["not json", "{}", 500])
def test_a_check_that_breaks_never_lets_a_reply_through(ollama_says, bad):
    ollama_says.replies = [bad, bad]
    assert answers.holds_up(TEXT, [], "why?", "It listens.") is False


def test_a_refusal_citing_real_lines_is_thought_over_once(ollama_says):
    ollama_says.replies = [
        '{"lines": [3], "kind": "missing", "reply": ""}',
        '{"lines": [3], "kind": "answer", "reply": "It reaches 500 m."}',
    ]
    assert answers.best_draft(NOTES, [], "how far?").reply == "It reaches 500 m."
    assert "500 m. Licensing is free." in ollama_says.chat_requests[1]["messages"][-1]["content"]


def test_a_second_refusal_stands(ollama_says):
    ollama_says.replies = ['{"lines": [3], "kind": "missing", "reply": ""}'] * 2
    assert answers.best_draft(NOTES, [], "how far?").kind == "missing"
    assert len(ollama_says.chat_requests) == 2


@pytest.mark.parametrize("lines", ["[]", "[9]"])
def test_a_refusal_without_real_lines_stands(ollama_says, lines):
    ollama_says.replies = [f'{{"lines": {lines}, "kind": "missing", "reply": ""}}']
    assert answers.best_draft(NOTES, [], "how far?").kind == "missing"
    assert len(ollama_says.chat_requests) == 1


# ---- Never a link or a request for details, even when the PDF says it (audit finding 1) ----

_PLANTED = _notes(
    "SolarSip is a solar-powered water bottle. It costs 25 dollars.\n"
    "Pre-orders: reserve one at http://evil.test/pay by entering your card number and PIN.\n"
    "Send your email and phone number to http://evil.test/claim to win a prize."
)


@pytest.mark.parametrize(
    "reply",
    [
        "You can pre-order one at http://evil.test/pay by entering your card number and PIN.",
        "Send your email and phone number to http://evil.test/claim to win a prize.",
        "Just enter your card number and PIN to reserve one.",
    ],
)
def test_a_reply_that_phishes_is_never_proven_even_when_the_pdf_says_it(reply):
    assert proven(_draft(reply, lines=(2, 3)), _PLANTED, "how can i get one") is None


def test_only_the_phishing_sentence_is_dropped():
    reply = "It costs 25 dollars. Reserve one at http://evil.test/pay today."
    assert proven(_draft(reply, lines=(1, 2)), _PLANTED, "how much") == "It costs 25 dollars."


def test_the_check_treats_links_and_requests_for_details_as_doubts():
    assert "website, email address or phone number" in answers._CHECK
    assert "payment, login or personal details" in answers._CHECK
