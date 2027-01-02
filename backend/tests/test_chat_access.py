"""POST /api/chat follows the caller x project table in contracts/http-api.md."""

import pytest

EXISTING = "Project.pdf"


@pytest.fixture
def chat(monkeypatch):
    """Stub the LLM, dataset/QR lookups and analytics; returns the recorded ask_lumira calls."""
    import analytics
    from routes import chat as chat_module

    calls: list[tuple] = []
    state = {"qr_active": True}

    def fake_ask(message, active_file, session_id=None, allowed=None):
        calls.append((message, active_file, session_id))
        fake_ask.allowed = allowed
        return iter(["ok"])

    monkeypatch.setattr(chat_module, "ask_lumira", fake_ask)
    monkeypatch.setattr(chat_module, "_dataset_exists", lambda f: not f or f == EXISTING)
    monkeypatch.setattr(chat_module, "_is_qr_active", lambda f: state["qr_active"])
    monkeypatch.setattr(analytics, "log_message", lambda *a, **k: None)
    return calls, state


def _post(client, active_file=None, headers=None):
    body = {"message": "What does it do?", "session_id": "s_1_abcdef"}
    if active_file is not None:
        body["active_file"] = active_file
    return client.post("/api/chat", json=body, headers=headers or {})


def test_visitor_without_project_is_401(client, chat):
    calls, _ = chat
    response = _post(client)
    assert response.status_code == 401
    assert response.json() == {"detail": "Not authenticated"}
    assert calls == []


def test_visitor_missing_project_is_404(client, chat):
    calls, _ = chat
    assert _post(client, "Nope.pdf").status_code == 404
    assert calls == []


@pytest.mark.parametrize("_state", ["inactive", "destroyed"])
def test_visitor_qr_not_active_is_403(client, chat, _state):
    calls, state = chat
    state["qr_active"] = False
    assert _post(client, EXISTING).status_code == 403
    assert calls == []


def test_visitor_active_qr_streams_answer(client, chat):
    calls, _ = chat
    response = _post(client, EXISTING)
    assert response.status_code == 200
    assert response.text == "ok"
    assert calls == [("What does it do?", EXISTING, "s_1_abcdef")]


def test_exhibitor_without_project_gets_all_projects_answer(client, chat, auth_headers):
    calls, _ = chat
    response = _post(client, headers=auth_headers())
    assert response.status_code == 200
    assert response.text == "ok"
    assert calls[0][1] is None


def test_exhibitor_missing_project_is_404(client, chat, auth_headers):
    calls, _ = chat
    assert _post(client, "Nope.pdf", headers=auth_headers()).status_code == 404
    assert calls == []


@pytest.mark.parametrize("qr_active", [True, False])
def test_exhibitor_any_qr_state_streams_answer(client, chat, auth_headers, qr_active):
    calls, state = chat
    state["qr_active"] = qr_active
    response = _post(client, EXISTING, headers=auth_headers())
    assert response.status_code == 200
    assert response.text == "ok"


def test_invalid_token_is_treated_as_visitor(client, chat, make_token):
    calls, state = chat
    bad = {"Authorization": f"Bearer {make_token('exhibitor@example.com', secret='w' * 64)}"}
    assert _post(client, headers=bad).status_code == 401
    state["qr_active"] = False
    assert _post(client, EXISTING, headers=bad).status_code == 403
    state["qr_active"] = True
    assert _post(client, EXISTING, headers=bad).status_code == 200


def test_a_visitor_may_be_routed_only_to_projects_with_an_active_qr(client, chat):
    from routes import chat as chat_module

    _, state = chat
    assert _post(client, EXISTING).status_code == 200
    allowed = chat_module.ask_lumira.allowed
    assert allowed(EXISTING) and not allowed("Nope.pdf")
    state["qr_active"] = False
    assert not allowed(EXISTING)


def test_an_exhibitor_may_be_routed_to_any_existing_project(client, chat, auth_headers):
    from routes import chat as chat_module

    _, state = chat
    state["qr_active"] = False
    assert _post(client, EXISTING, headers=auth_headers()).status_code == 200
    allowed = chat_module.ask_lumira.allowed
    assert allowed(EXISTING) and not allowed("Nope.pdf")
