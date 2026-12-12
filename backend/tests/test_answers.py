"""Nothing reaches a visitor unless the project's own PDF backs it up."""

import pytest

from services import answers
from services.answers import Draft, proven

NOTES = """GUARD listens for gunshots with an INMP441 microphone and an ESP32. Accuracy is 94.5%.
It fires at a score of 0.90. A setup costs 3,450 INR. Guided by Dr. Ann Roy. Range is approximately
500 m. Licensing is free."""


def _draft(reply, quote="listens for gunshots", kind="answer"):
    return Draft(kind=kind, quote=quote, reply=reply)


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


@pytest.mark.parametrize(
    "quote", ["", "the battery lasts a year", "gun", "listens to birds all day"]
)
def test_an_answer_without_real_words_from_the_pdf_is_refused(quote):
    assert proven(_draft("It listens for gunshots.", quote=quote), NOTES, "q") is None


def test_a_quote_may_differ_in_case_spacing_and_punctuation():
    quote = "guard  LISTENS for\ngunshots, with an inmp441 microphone"
    assert proven(_draft("It listens.", quote=quote), NOTES, "q") == "It listens."


@pytest.mark.parametrize("gap", [" ... ", "...", "\u2026", "\n", "; "])
def test_a_quote_may_skip_words(gap):
    quote = f"listens for gunshots{gap}A setup costs 3,450 INR"
    assert proven(_draft("It listens.", quote=quote), NOTES, "q") == "It listens."
    invented = f"listens for gunshots{gap}the battery lasts a year"
    assert proven(_draft("It listens.", quote=invented), NOTES, "q") is None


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


@pytest.fixture
def pdf(monkeypatch, tmp_path):
    (tmp_path / "A.pdf").write_bytes(b"%PDF-")
    monkeypatch.setattr(answers, "DATASET_DIR", tmp_path)
    searched = []
    monkeypatch.setattr(
        answers, "_search", lambda project, question: searched.append(question) or "found by search"
    )
    return searched


def _lines(monkeypatch, text, seen=None):
    def lines_of(project, path):
        if seen is not None:
            seen.append((project, path))
        return [(1, text)] if text else []

    monkeypatch.setattr(answers.store, "lines_of", lines_of)


def test_a_pdf_that_fits_is_given_whole(pdf, monkeypatch):
    seen = []
    _lines(monkeypatch, "all of it", seen)
    assert answers.notes_for("A.pdf", "q") == "all of it"
    assert pdf == []
    assert seen == [("A.pdf", answers.DATASET_DIR / "A.pdf")]  # the PDF, for before it's indexed


def test_the_pdf_keeps_its_original_line_layout(pdf, monkeypatch):
    # The answer model quotes the PDF more faithfully when lines end " \n" as pypdf gives
    # them; joined with a bare "\n" it paraphrases (specs/004-rag-agent verification.md, US1).
    monkeypatch.setattr(
        answers.store, "lines_of", lambda project, path: [(1, "First line"), (2, "second line")]
    )
    assert answers.notes_for("A.pdf", "q") == "First line \nsecond line"


def test_a_long_pdf_is_searched(pdf, monkeypatch):
    _lines(monkeypatch, "x" * (answers.MAX_NOTES + 1))
    assert answers.notes_for("A.pdf", "q") == "found by search"
    assert pdf == ["q"]


def test_an_unreadable_pdf_is_searched(pdf, monkeypatch):
    _lines(monkeypatch, "")
    assert answers.notes_for("A.pdf", "q") == "found by search"


def test_an_index_error_falls_back_to_search(pdf, monkeypatch, caplog):
    def broken(project, path):
        raise RuntimeError("database is locked")

    monkeypatch.setattr(answers.store, "lines_of", broken)
    assert answers.notes_for("A.pdf", "q") == "found by search"
    assert "could not be read" in caplog.text


def test_all_projects_chat_is_searched(pdf):
    assert answers.notes_for(None, "q") == "found by search"


def test_a_project_name_cannot_leave_the_dataset_folder(pdf, monkeypatch):
    seen = []
    _lines(monkeypatch, "text", seen)
    answers.notes_for("../../secret.pdf", "q")
    assert seen == [("secret.pdf", answers.DATASET_DIR / "secret.pdf")]


def test_search_reads_the_index(migrated_db, tmp_path):
    from rag import index
    from tests.pdf_maker import filler, make_pdf

    path = make_pdf(
        tmp_path / "Guard.pdf",
        [["GUARD", "1. Power", "It runs on a solar panel.", *filler("power", 30)]],
    )
    index.index_pdf(path)
    found = answers._search("Guard.pdf", "solar panel")
    assert "solar panel" in found
    assert "It runs on a solar panel. \n" in found  # the same line layout as a whole PDF
    assert len(found) <= answers.MAX_NOTES
    everywhere = answers._search(None, "solar panel")
    assert "[Guard] " in everywhere


def test_search_gives_passages_in_the_pdfs_order(migrated_db, tmp_path):
    from rag import index
    from tests.pdf_maker import filler, make_pdf

    path = make_pdf(
        tmp_path / "Guard.pdf",
        [
            ["GUARD", "1. Radio", "It sends alerts over LoRaWAN.", *filler("radio", 20)],
            ["2. Power", "It runs on a solar panel.", *filler("power", 20)],
        ],
    )
    index.index_pdf(path)
    found = answers._search("Guard.pdf", "solar panel or LoRaWAN radio")
    assert found.index("LoRaWAN") < found.index("solar panel")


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

    ollama_says.replies = ['{"quote": "a", "kind": "answer", "reply": "b"}']
    turns = [("user", "hello?"), ("assistant", "It listens.")]
    assert answers.write(NOTES, turns, "why?") == Draft("answer", "a", "b")

    [request] = ollama_says.chat_requests
    assert request["model"] == answer_model.MODEL
    assert request["keep_alive"] == answer_model.KEEP_ALIVE
    assert request["options"]["num_ctx"] == answer_model.CONTEXT_TOKENS
    assert request["think"] is False
    roles = [message["role"] for message in request["messages"]]
    assert roles == ["system", "user", "assistant", "user"]
    assert NOTES in request["messages"][0]["content"]
    assert request["messages"][-1]["content"] == "why?"


@pytest.mark.parametrize(
    "bad", ["not json", "{}", '{"quote": 1, "kind": "answer", "reply": "x"}', 500]
)
def test_a_muddled_model_gets_one_more_try(ollama_says, bad):
    ollama_says.replies = [bad, '{"quote": "", "kind": "missing", "reply": ""}']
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
    assert answers.holds_up(NOTES, [("user", "hi?")], "why?", "It listens.") is kept
    [request] = ollama_says.chat_requests
    asked = request["messages"][-1]["content"]
    assert "hi?" in asked and "why?" in asked and "It listens." in asked
    assert NOTES in request["messages"][0]["content"]


def test_a_reply_with_no_evidence_does_not_hold_up(ollama_says):
    ollama_says.replies = ['{"evidence": "None.", "doubt": "none", "verdict": "supported"}']
    assert answers.holds_up(NOTES, [], "why?", "It listens.") is False


@pytest.mark.parametrize("bad", ["not json", "{}", 500])
def test_a_check_that_breaks_never_lets_a_reply_through(ollama_says, bad):
    ollama_says.replies = [bad, bad]
    assert answers.holds_up(NOTES, [], "why?", "It listens.") is False


def test_a_refusal_with_a_real_quote_is_thought_over(ollama_says):
    ollama_says.replies = [
        '{"quote": "approximately 500 m", "kind": "missing", "reply": ""}',
        '{"quote": "approximately 500 m", "kind": "answer", "reply": "It reaches 500 m."}',
    ]
    assert answers.best_draft(NOTES, [], "how far?").reply == "It reaches 500 m."
    assert "approximately 500 m" in ollama_says.chat_requests[1]["messages"][-1]["content"]


@pytest.mark.parametrize("quote", ["", "the battery lasts a year"])
def test_a_refusal_without_a_real_quote_stands(ollama_says, quote):
    ollama_says.replies = [f'{{"quote": "{quote}", "kind": "missing", "reply": ""}}']
    assert answers.best_draft(NOTES, [], "how far?").kind == "missing"
    assert len(ollama_says.chat_requests) == 1
