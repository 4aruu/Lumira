"""GET /api/suggestions: questions to tap, all covered by the project's own PDF."""

import pytest

PROJECT = "Project.pdf"
NOTES = "1. Introduction\nX\n5. Methodology\nX\n13. Recommendations\nX"


@pytest.fixture
def project(monkeypatch):
    from routes import chat
    from services import answers

    state = {"active": True}
    monkeypatch.setattr(chat, "_dataset_exists", lambda f: f == PROJECT)
    monkeypatch.setattr(chat, "_is_qr_active", lambda f: state["active"])
    monkeypatch.setattr(answers, "notes_for", lambda project, question: NOTES)
    return state


def _get(client, name=PROJECT, headers=None):
    return client.get("/api/suggestions", params={"project": name}, headers=headers or {})


def test_the_questions_are_ones_the_pdf_covers(client, project):
    response = _get(client)
    assert response.status_code == 200
    assert response.json() == {
        "questions": [
            "What problem does it solve?",
            "How does it work?",
            "What are the plans for the future?",
        ]
    }


def test_a_missing_project_is_404(client, project):
    assert _get(client, "Nope.pdf").status_code == 404


def test_a_visitor_cannot_see_a_project_that_is_switched_off(client, project):
    project["active"] = False
    assert _get(client).status_code == 403


def test_the_exhibitor_can(client, project, auth_headers):
    project["active"] = False
    assert _get(client, headers=auth_headers()).status_code == 200


@pytest.mark.parametrize("query", ["", "?project="])
def test_a_project_is_required(client, project, query):
    assert client.get(f"/api/suggestions{query}").status_code == 422
