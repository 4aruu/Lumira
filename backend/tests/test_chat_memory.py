"""T055 review: a visitor can't reach the exhibitor's all-projects chat memory (SC-004)."""

import pytest


@pytest.fixture
def memory_key():
    from bot import _memory_key

    return _memory_key


EXHIBITOR_ALL_PROJECTS = (None, None)  # (session_id, active_file) the dashboard sends


@pytest.mark.parametrize("session_id", ["__global__", "Active.pdf", None])
def test_visitor_never_shares_the_exhibitor_all_projects_memory(memory_key, session_id):
    assert memory_key(session_id, "Active.pdf") != memory_key(*EXHIBITOR_ALL_PROJECTS)


def test_same_session_on_two_projects_keeps_separate_memory(memory_key):
    assert memory_key("s_1_abcdef", "A.pdf") != memory_key("s_1_abcdef", "B.pdf")


def test_project_key_cannot_be_forged_through_the_session_id(memory_key):
    # The separator can't appear in a valid session id or a sanitized filename.
    assert memory_key("B.pdf", "A.pdf") != memory_key("A.pdf", "B.pdf")
    assert memory_key("s_1", "A.pdf") == memory_key("s_1", "A.pdf")  # stable across calls


def test_history_does_not_cross_from_exhibitor_to_visitor(monkeypatch):
    import bot

    monkeypatch.setattr(bot, "_visitors", type(bot._visitors)())
    bot._visitor(*EXHIBITOR_ALL_PROJECTS).turns.append(("assistant", "Secret from Inactive.pdf"))
    assert not bot._visitor("__global__", "Active.pdf").turns
    assert bot._visitor(*EXHIBITOR_ALL_PROJECTS).turns  # still there for the exhibitor
