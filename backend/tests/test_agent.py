"""US3 (T028): the agent. Route, gather, gate, answer, prove, check, retry once, pages.

The answer model is the fake Ollama server, so the real client, prompts and parsing are used.
"""

import json

import pytest

from tests.pdf_maker import filler, make_pdf

GUARD = [
    [
        "GUARD: Gunshot Recognition Device",
        "1. Power",
        "The node runs from a lithium battery charged by a small panel.",
        *filler("power", 3),
    ],
    [
        "2. Detection",
        "A TinyML model hears gunshots and ignores thunder.",
        "Accuracy is 94.5% on the test recordings.",
        *filler("detection", 3),
    ],
]
FOOD = [
    [
        "NutriSwap: Sustainable Food Discovery",
        "1. Swaps",
        "NutriSwap suggests a greener food when you scan a barcode.",
        *filler("swap", 4),
    ]
]
WORDS = "alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima".split()


def _long_pdf_pages() -> list[list[str]]:
    """Well over MAX_NOTES characters; lines over 80 characters are never taken for headers."""
    pages = []
    for word in WORDS:
        line = f"The {word} part of the device is explained here in careful, complete words"
        pages.append(
            [f"{line} for visitor {n} of the {word} group at the booth." for n in range(30)]
        )
    pages[5].insert(0, "The solar panel charges the battery every sunny morning at dawn.")
    return pages


@pytest.fixture
def booth(migrated_db, tmp_path, monkeypatch):
    from rag import agent, index

    folder = tmp_path / "Dataset"
    folder.mkdir(exist_ok=True)  # isolated_storage may have made it
    monkeypatch.setattr(agent, "DATASET_DIR", folder)
    index.index_pdf(make_pdf(folder / "GUARD.pdf", GUARD))
    index.index_pdf(make_pdf(folder / "NutriSwap.pdf", FOOD))
    return folder


@pytest.fixture
def model(monkeypatch):
    from services import answer_model
    from tests.fake_ollama import fake_ollama

    with fake_ollama([answer_model.MODEL]) as server:
        monkeypatch.setenv("OLLAMA_HOST", f"127.0.0.1:{server.port}")
        yield server


@pytest.fixture(autouse=True)
def relevance_min(monkeypatch):
    """The gate is open unless a test sets it: the fake embedder's scores aren't real ones."""
    from core.config import get_settings

    def set_min(value: str) -> None:
        monkeypatch.setenv("RAG_RELEVANCE_MIN", value)
        get_settings.cache_clear()

    set_min("0.0")
    yield set_min
    get_settings.cache_clear()


def _drafted(lines, reply="", kind="answer"):
    return json.dumps({"lines": lines, "kind": kind, "reply": reply})


def _verdict(verdict="supported", evidence="it says so"):
    return json.dumps({"evidence": evidence, "doubt": "none", "verdict": verdict})


def _number(project, text, question="q", allowed=lambda project: False):
    """The prompt line number of the line that contains text, as the agent will number it."""
    from rag import agent

    notes = agent.gather(question, agent.route(question, project, allowed)).notes
    return next(n for n, line in enumerate(notes.lines, 1) if text in line.text)


def _ask(question, project="GUARD.pdf", turns=(), allowed=lambda project: False):
    from rag import agent

    return agent.answer(question, project, list(turns), allowed)


# ---- An answer and its pages -------------------------------------------------------------


def test_an_answer_names_the_pages_of_the_lines_it_cites(booth, model):
    from rag.agent import Reply

    power = _number("GUARD.pdf", "lithium battery")
    hears = _number("GUARD.pdf", "TinyML model")
    model.replies = [
        _drafted([power, hears], "It runs on a battery and hears gunshots."),
        _verdict(),
    ]
    reply = _ask("how does it work")
    assert reply == Reply(
        text="It runs on a battery and hears gunshots.",
        pages=[1, 2],
        project="GUARD.pdf",
        checked=True,
    )


def test_the_pages_are_distinct_and_in_order(booth, model):
    hears = _number("GUARD.pdf", "TinyML model")
    accuracy = _number("GUARD.pdf", "Accuracy is 94.5%")
    power = _number("GUARD.pdf", "lithium battery")
    model.replies = [_drafted([accuracy, hears, power], "It's 94.5% accurate."), _verdict()]
    assert _ask("how good is it").pages == [1, 2]


def test_the_model_sees_numbered_lines(booth, model):
    model.replies = [_drafted([], kind="missing")]
    _ask("what is it")
    system = model.chat_requests[0]["messages"][0]["content"]
    power = _number("GUARD.pdf", "lithium battery")
    assert f"L{power} The node runs from a lithium battery" in system


# ---- Proof -------------------------------------------------------------------------------


@pytest.mark.parametrize("lines", [[], [999], [0], [1, 999]])
def test_a_cited_line_that_does_not_exist_is_refused(booth, model, lines):
    from rag.agent import Refusal

    model.replies = [_drafted(lines, "It hears gunshots.")]
    result = _ask("what does it hear")
    assert isinstance(result, Refusal)
    assert result.reason == "proof"
    assert len(model.chat_requests) == 1  # never checked, never shown


@pytest.mark.parametrize("reply", ["It's 99% accurate.", "Microsoft built it."])
def test_a_number_or_name_not_in_the_pdf_is_refused(booth, model, reply):
    accuracy = _number("GUARD.pdf", "Accuracy is 94.5%")
    model.replies = [_drafted([accuracy], reply)]
    assert _ask("how accurate is it").reason == "proof"


# ---- The check ---------------------------------------------------------------------------


def test_the_check_can_refuse_a_proven_answer(booth, model):
    hears = _number("GUARD.pdf", "TinyML model")
    model.replies = [_drafted([hears], "It hears gunshots."), _verdict("unsupported")]
    assert _ask("what does it hear").reason == "check"


def test_the_check_is_given_the_cited_lines_in_context_not_the_pdf(booth, model):
    hears = _number("GUARD.pdf", "TinyML model")
    model.replies = [_drafted([hears], "It hears gunshots."), _verdict()]
    _ask("what does it hear")
    check = json.dumps(model.chat_requests[1]["messages"])
    assert "TinyML model hears gunshots" in check
    assert "2. Detection" in check  # the heading it sits under
    assert "Accuracy is 94.5%" in check  # the next line
    assert "lithium" not in check  # far away


# ---- The second thought ------------------------------------------------------------------


def test_missing_with_real_cited_lines_is_asked_once_more(booth, model):
    hears = _number("GUARD.pdf", "TinyML model")
    model.replies = [
        _drafted([hears], kind="missing"),
        _drafted([hears], "It hears gunshots."),
        _verdict(),
    ]
    assert _ask("does it hear guns").text == "It hears gunshots."
    second = model.chat_requests[1]["messages"][-1]["content"]
    assert "TinyML model hears gunshots" in second


def test_the_second_thought_happens_only_once(booth, model):
    hears = _number("GUARD.pdf", "TinyML model")
    model.replies = [_drafted([hears], kind="missing"), _drafted([hears], kind="missing")]
    result = _ask("does it hear guns")
    assert result.reason == "missing"
    assert len(model.chat_requests) == 2


@pytest.mark.parametrize("lines", [[], [999]])
def test_missing_without_real_lines_is_not_asked_again(booth, model, lines):
    model.replies = [_drafted(lines, kind="missing")]
    assert _ask("how heavy is it").reason == "missing"
    assert len(model.chat_requests) == 1


@pytest.mark.parametrize("kind", ["trick", "upset", "praise", "chat"])
def test_a_mood_is_its_own_reason(booth, model, kind):
    model.replies = [_drafted([], kind=kind)]
    assert _ask("blah").reason == kind


def test_a_muddled_model_is_refused_politely(booth, model):
    model.replies = ["not json", "not json"]
    assert _ask("what is it").reason == "muddled"


# ---- The gate ----------------------------------------------------------------------------


def test_the_gate_stops_an_unrelated_question_before_the_model(booth, model, relevance_min):
    relevance_min("0.9")
    result = _ask("zebra xylophone quantum")
    assert result.reason == "gate"
    assert model.chat_requests == []


def test_the_gate_lets_a_keyword_hit_through(booth, model, relevance_min):
    relevance_min("0.9")
    model.replies = [_drafted([], kind="missing")]
    _ask("does the battery last")
    assert len(model.chat_requests) == 1


# ---- Time limits -------------------------------------------------------------------------


def test_a_slow_answer_is_a_timeout(booth, model, monkeypatch):
    from rag import agent

    monkeypatch.setitem(agent.LIMITS, "answer", 0.3)
    model.delay = 1.0
    model.replies = [_drafted([], kind="missing")]
    assert _ask("what is it").reason == "timeout"


def test_a_question_over_its_whole_limit_is_not_checked(booth, model, monkeypatch):
    from rag import agent

    monkeypatch.setitem(agent.LIMITS, "question", 0.0)
    hears = _number("GUARD.pdf", "TinyML model")
    model.replies = [_drafted([hears], "It hears gunshots.")]
    assert _ask("what does it hear").reason == "timeout"
    assert len(model.chat_requests) == 1


def test_a_slow_search_is_a_timeout(booth, model, monkeypatch):
    from rag import agent

    monkeypatch.setitem(agent.LIMITS, "search", 0.0)
    assert _ask("what does it hear").reason == "timeout"
    assert model.chat_requests == []


# ---- Gathering ---------------------------------------------------------------------------


def test_a_pdf_that_fits_is_gathered_whole(booth):
    from rag import agent

    gathered = agent.gather("does it ignore thunder", ["GUARD.pdf"])
    text = gathered.notes.text
    assert "lithium battery" in text and "ignores thunder" in text
    assert gathered.relevant


def test_the_pdf_keeps_its_original_line_layout(booth):
    # The answer model quotes the PDF more faithfully when lines end " \n" as pypdf gives
    # them; with a bare "\n" it paraphrases (specs/004-rag-agent verification.md, US1).
    from rag import agent

    text = agent.gather("q", ["GUARD.pdf"]).notes.text
    assert "GUARD: Gunshot Recognition Device \n1. Power \n" in text


def test_a_long_pdf_is_gathered_from_search(booth):
    from rag import agent, index
    from services import answers

    index.index_pdf(make_pdf(booth / "Long.pdf", _long_pdf_pages()))
    text = agent.gather("does a solar panel charge it", ["Long.pdf"]).notes.text
    assert "solar panel charges the battery" in text
    assert len(text) <= answers.MAX_NOTES


def test_searched_passages_keep_the_pdfs_order(booth):
    from rag import agent, index

    index.index_pdf(make_pdf(booth / "Long.pdf", _long_pdf_pages()))
    notes = agent.gather("solar panel or the alpha part", ["Long.pdf"]).notes
    pages = [line.page for line in notes.lines]
    assert pages == sorted(pages)


def test_a_pdf_not_yet_indexed_is_read_whole_with_pages(booth, model):
    make_pdf(booth / "Fresh.pdf", GUARD)  # on disk, never indexed
    hears = _number("Fresh.pdf", "TinyML model")
    model.replies = [_drafted([hears], "It hears gunshots."), _verdict()]
    reply = _ask("what does it hear", "Fresh.pdf")
    assert (reply.text, reply.pages, reply.project) == ("It hears gunshots.", [2], "Fresh.pdf")


def test_an_index_error_falls_back_to_search(booth, monkeypatch, caplog):
    from rag import agent

    def broken(project, path=None):
        raise RuntimeError("database is locked")

    monkeypatch.setattr(agent.store, "lines_of", broken)
    text = agent.gather("does it hear gunshots", ["GUARD.pdf"]).notes.text
    assert "TinyML model hears gunshots" in text
    assert "could not be read" in caplog.text


def test_a_project_name_cannot_leave_the_dataset_folder(booth, monkeypatch):
    from rag import agent

    seen = []
    monkeypatch.setattr(agent.store, "lines_of", lambda project, path=None: seen.append(path) or [])
    agent.gather("q", ["../../secret.pdf"])
    assert seen == [booth / "secret.pdf"]


# ---- Several projects --------------------------------------------------------------------


def test_another_project_is_routed_only_when_allowed(booth):
    from rag import agent

    question = "what does NutriSwap suggest"
    assert agent.route(question, "GUARD.pdf", lambda project: False) == ["GUARD.pdf"]
    assert agent.route(question, "GUARD.pdf", lambda project: True) == [
        "GUARD.pdf",
        "NutriSwap.pdf",
    ]


def test_an_answer_from_another_project_names_that_project(booth, model):
    allowed = lambda project: True  # noqa: E731
    question = "what does NutriSwap suggest"
    swap = _number("GUARD.pdf", "greener food", question, allowed)
    model.replies = [_drafted([swap], "NutriSwap suggests a greener food."), _verdict()]
    reply = _ask(question, allowed=allowed)
    assert (reply.project, reply.pages) == ("NutriSwap.pdf", [1])


def test_several_projects_are_labelled_for_the_model(booth, model):
    model.replies = [_drafted([], kind="missing")]
    _ask("what does NutriSwap suggest", allowed=lambda project: True)
    system = model.chat_requests[0]["messages"][0]["content"]
    assert "[GUARD]" in system and "[NutriSwap]" in system


def test_all_projects_chat_searches_every_allowed_project(booth, model):
    from rag import agent

    question = "barcode or gunshots"
    projects = agent.route(question, None, lambda project: project != "GUARD.pdf")
    assert projects == ["NutriSwap.pdf"]


# ---- Draft then confirm, for the doorway -------------------------------------------------


def test_a_draft_can_be_confirmed_later(booth, model):
    from rag import agent

    hears = _number("GUARD.pdf", "TinyML model")
    model.replies = [_drafted([hears], "It hears gunshots."), _verdict()]
    proven = agent.draft("what does it hear", "GUARD.pdf", [], lambda project: False)
    assert proven.text == "It hears gunshots."
    assert len(model.chat_requests) == 1  # not checked yet
    assert agent.confirm(proven).pages == [2]


# ---- Cached answers (US4) ----------------------------------------------------------------


def test_a_checked_answer_is_reused_without_the_model(booth, model):
    hears = _number("GUARD.pdf", "TinyML model")
    model.replies = [_drafted([hears], "It hears gunshots."), _verdict()]
    first = _ask("What does it hear?")
    asked = len(model.chat_requests)
    assert _ask("what does it hear") == first
    assert len(model.chat_requests) == asked


def test_a_cached_answer_is_reused_later_in_a_conversation(booth, model):
    hears = _number("GUARD.pdf", "TinyML model")
    model.replies = [_drafted([hears], "It hears gunshots."), _verdict()]
    first = _ask("What does it hear?")
    asked = len(model.chat_requests)
    assert _ask("What does it hear?", turns=[("user", "hi"), ("assistant", "Hello!")]) == first
    assert len(model.chat_requests) == asked


def test_an_answer_given_mid_conversation_is_not_kept(booth, model):
    hears = _number("GUARD.pdf", "TinyML model")
    model.replies = [_drafted([hears], "It hears gunshots."), _verdict()] * 2
    _ask("What does it hear?", turns=[("user", "what is it"), ("assistant", "A device.")])
    _ask("What does it hear?")
    assert len(model.chat_requests) == 4


def test_a_follow_up_is_never_kept_or_reused(booth, model):
    from rag import agent

    hears = _number("GUARD.pdf", "TinyML model")
    model.replies = [_drafted([hears], "It hears gunshots."), _verdict()] * 4
    question = "Tell me something else about it that you haven't told me yet."
    for _ in range(2):
        drafted = agent.draft(question, "GUARD.pdf", [], lambda p: False, follow_up=True)
        agent.confirm(drafted)
    assert len(model.chat_requests) == 4
    _ask("What does it hear?")
    drafted = agent.draft("What does it hear?", "GUARD.pdf", [], lambda p: False, follow_up=True)
    assert isinstance(drafted, agent.Proven)  # asked afresh, not taken from the cache


def test_a_refused_answer_is_not_kept(booth, model):
    model.replies = [_drafted([], kind="missing"), _drafted([], kind="missing")]
    _ask("Does it have a warranty?")
    asked = len(model.chat_requests)
    model.replies = [_drafted([], kind="missing")]
    _ask("Does it have a warranty?")
    assert len(model.chat_requests) > asked


def test_an_answer_from_two_projects_is_not_kept(booth, model):
    allowed = lambda project: True  # noqa: E731
    question = "what does NutriSwap suggest"
    swap = _number("GUARD.pdf", "greener food", question, allowed)
    model.replies = [_drafted([swap], "NutriSwap suggests a greener food."), _verdict()] * 2
    _ask(question, allowed=allowed)
    _ask(question, allowed=allowed)
    assert len(model.chat_requests) == 4


def test_all_projects_chat_is_not_kept(booth, model):
    from rag import agent

    allowed = lambda project: True  # noqa: E731
    hears = _number(None, "TinyML model", "what does it hear", allowed)
    model.replies = [_drafted([hears], "It hears gunshots."), _verdict()] * 2
    agent.answer("what does it hear", None, [], allowed)
    agent.answer("what does it hear", None, [], allowed)
    assert len(model.chat_requests) == 4


def test_a_new_version_of_the_pdf_is_answered_afresh(booth, model):
    from rag import index

    hears = _number("GUARD.pdf", "TinyML model")
    model.replies = [_drafted([hears], "It hears gunshots."), _verdict()]
    _ask("What does it hear?")
    make_pdf(booth / "GUARD.pdf", [*GUARD, ["3. Range", "It hears up to a kilometre away."]])
    index.index_pdf(booth / "GUARD.pdf")
    hears = _number("GUARD.pdf", "TinyML model")
    model.replies = [_drafted([hears], "It hears gunshots."), _verdict()]
    asked = len(model.chat_requests)
    _ask("What does it hear?")
    assert len(model.chat_requests) == asked + 2
