"""US4 (T039): checked answers are kept and reused until the project's PDF changes.

research R12, data-model.md "In-memory structures".
"""

from types import SimpleNamespace

import pytest

from tests.pdf_maker import filler, make_pdf

PAGES = [
    ["GUARD: Gunshot Recognition Device", "1. Power", "It runs on a battery.", *filler("p", 3)]
]


def _reply(text="It runs on a battery.", project="GUARD.pdf", checked=True):
    from rag.agent import Reply

    return Reply(text, [1], project, checked)


# ---- Keys --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "asked",
    ["How does it work?", "how does it work", "  HOW   does it work?! ", "How, does it work..."],
)
def test_the_same_question_ignoring_case_spacing_and_punctuation_is_reused(asked):
    from rag import cache

    cache.put("GUARD.pdf", 7, "How does it work?", _reply())
    assert cache.get("GUARD.pdf", 7, asked) == _reply()


@pytest.mark.parametrize("asked", ["How does it really work?", "How does the power work?"])
def test_other_wording_is_not_reused(asked):
    from rag import cache

    cache.put("GUARD.pdf", 7, "How does it work?", _reply())
    assert cache.get("GUARD.pdf", 7, asked) is None


def test_another_version_of_the_pdf_is_not_answered_from_the_old_one():
    from rag import cache

    cache.put("GUARD.pdf", 7, "How does it work?", _reply())
    assert cache.get("GUARD.pdf", 8, "How does it work?") is None


def test_another_project_is_not_answered_from_this_one():
    from rag import cache

    cache.put("GUARD.pdf", 7, "How does it work?", _reply())
    assert cache.get("NutriSwap.pdf", 7, "How does it work?") is None


def test_an_unchecked_reply_is_never_kept():
    from rag import cache

    cache.put("GUARD.pdf", 7, "How does it work?", _reply(checked=False))
    assert cache.get("GUARD.pdf", 7, "How does it work?") is None


def test_at_most_512_answers_are_kept_and_the_least_recently_used_goes_first():
    from rag import cache

    for number in range(cache.MAX_ENTRIES):
        cache.put("GUARD.pdf", 7, f"question {number}", _reply())
    cache.get("GUARD.pdf", 7, "question 0")  # used just now, so kept
    cache.put("GUARD.pdf", 7, "one too many", _reply())
    assert cache.get("GUARD.pdf", 7, "question 0") is not None
    assert cache.get("GUARD.pdf", 7, "question 1") is None
    assert cache.get("GUARD.pdf", 7, "one too many") is not None


def test_evict_drops_only_that_project():
    from rag import cache

    cache.put("GUARD.pdf", 7, "How does it work?", _reply())
    cache.put("NutriSwap.pdf", 9, "How does it work?", _reply(project="NutriSwap.pdf"))
    cache.evict("GUARD.pdf")
    assert cache.get("GUARD.pdf", 7, "How does it work?") is None
    assert cache.get("NutriSwap.pdf", 9, "How does it work?") is not None


# ---- The index keeps it honest -----------------------------------------------------------


@pytest.fixture
def guard(migrated_db, tmp_path):
    from rag import index, store

    pdf = make_pdf(tmp_path / "GUARD.pdf", PAGES)
    index.index_pdf(pdf)
    return pdf, store.active_document("GUARD.pdf").id


def test_a_new_version_of_the_pdf_drops_its_cached_answers(guard, tmp_path):
    from rag import cache, index, store

    pdf, old = guard
    cache.put("GUARD.pdf", old, "How does it work?", _reply())
    make_pdf(pdf, [[*PAGES[0], "It also has a solar panel."]])
    index.index_pdf(pdf)
    assert store.active_document("GUARD.pdf").id != old
    assert cache.get("GUARD.pdf", old, "How does it work?") is None


def test_an_unchanged_pdf_keeps_its_cached_answers(guard):
    from rag import cache, index

    pdf, document_id = guard
    cache.put("GUARD.pdf", document_id, "How does it work?", _reply())
    index.index_pdf(pdf)
    assert cache.get("GUARD.pdf", document_id, "How does it work?") is not None


def test_deleting_a_project_drops_its_cached_answers(guard):
    from rag import cache, index

    _, document_id = guard
    cache.put("GUARD.pdf", document_id, "How does it work?", _reply())
    index.remove("GUARD.pdf")
    assert cache.get("GUARD.pdf", document_id, "How does it work?") is None


def test_a_new_version_is_prepared_again(guard, prepared):
    assert prepared == ["GUARD.pdf"]


def test_startup_prepares_every_indexed_project(migrated_db, tmp_path, prepared):
    from rag import index

    folder = tmp_path / "Dataset"
    make_pdf(folder / "GUARD.pdf", PAGES)
    make_pdf(folder / "Other.pdf", [["Other: A Second Project", *filler("o", 4)]])
    index.sync_all(folder)
    assert sorted(set(prepared)) == ["GUARD.pdf", "Other.pdf"]
    prepared.clear()
    index.sync_all(folder)  # nothing changed, but a restart has an empty cache
    assert sorted(prepared) == ["GUARD.pdf", "Other.pdf"]


# ---- Prepared answers --------------------------------------------------------------------


@pytest.fixture
def answering(monkeypatch):
    """agent.answer, recorded; it answers every question unless told to refuse."""
    from rag import agent

    state = SimpleNamespace(asked=[], result=lambda question: _reply(f"Answer to {question}"))

    def _answer(question, project, turns, allowed, *, background=False):
        state.asked.append((question, project, turns, allowed(project), background))
        return state.result(question)

    monkeypatch.setattr(agent, "answer", _answer)
    return state


def test_prepare_answers_each_suggested_question_and_keeps_it(guard, answering):
    from rag import agent, cache
    from services.personality import topics_in

    _, document_id = guard
    cache.prepare("GUARD.pdf")
    questions = [topic.question for topic in topics_in(agent.text_of("GUARD.pdf"))]
    assert [question for question, *_ in answering.asked] == questions
    # A first question, from no one: no other project, and never turned away as busy.
    assert all(tuple(rest) == ("GUARD.pdf", [], False, True) for _, *rest in answering.asked)
    for question in questions:
        assert cache.get("GUARD.pdf", document_id, question).text == f"Answer to {question}"


def test_prepare_keeps_nothing_that_was_refused(guard, answering):
    from rag import agent, cache

    _, document_id = guard
    answering.result = lambda question: agent.Refusal("check")
    cache.prepare("GUARD.pdf")
    assert answering.asked
    assert cache.get("GUARD.pdf", document_id, answering.asked[0][0]) is None


def test_prepare_skips_what_is_already_kept(guard, answering):
    from rag import cache

    cache.prepare("GUARD.pdf")
    first = len(answering.asked)
    cache.prepare("GUARD.pdf")
    assert len(answering.asked) == first


def test_prepare_does_nothing_for_a_project_that_is_not_indexed(migrated_db, answering):
    from rag import cache

    cache.prepare("Missing.pdf")
    assert answering.asked == []


def test_a_failed_prepare_is_logged_not_raised(guard, answering, caplog):
    from rag import cache

    def _broken(question):
        raise ConnectionError("Ollama is off")

    answering.result = _broken
    cache.prepare("GUARD.pdf")
    assert "prepare failed" in caplog.text


def test_queued_projects_are_prepared_one_at_a_time_in_the_background(prepared, monkeypatch):
    import threading
    import time

    from rag import cache

    done, release, running = [], threading.Event(), threading.Event()

    def _prepare(project):
        running.set()
        release.wait(5)
        done.append(project)

    monkeypatch.setattr(cache, "prepare", _prepare)
    prepared.real("GUARD.pdf")
    assert running.wait(5)  # on its own thread: this test goes on meanwhile
    prepared.real("GUARD.pdf")  # a new version while the old one is prepared: again, later
    prepared.real("GUARD.pdf")  # already waiting: not twice
    release.set()
    deadline = time.monotonic() + 5
    while len(done) < 2 and time.monotonic() < deadline:
        time.sleep(0.01)
    time.sleep(0.05)
    assert done == ["GUARD.pdf", "GUARD.pdf"]
