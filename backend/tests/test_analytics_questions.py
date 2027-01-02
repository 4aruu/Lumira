"""The exhibitor stats count visitor questions, not every logged message.

Each /api/chat call logs two rows: the visitor's question (role "user") and Lumira's answer
(role "ai"). The question figures count only the "user" rows; the message figures stay as
they were, for any caller that still reads them.
"""

import analytics


def _log(project: str, role: str, hour: int, session_id: str = "s1") -> None:
    conn = analytics._get_conn()
    conn.execute(
        "INSERT INTO messages (session_id, project, role, timestamp) VALUES (?, ?, ?, ?)",
        (session_id, project, role, f"2026-12-13T{hour:02d}:15:00"),
    )
    conn.commit()


def _ask(project: str, hour: int, session_id: str = "s1") -> None:
    """One chat exchange, logged the way routes/chat.py logs it."""
    _log(project, "user", hour, session_id)
    _log(project, "ai", hour, session_id)


def _seed() -> None:
    analytics.start_session("s1", "a.pdf")
    analytics.start_session("s2", "a.pdf")
    analytics.start_session("s3", "b.pdf")
    _ask("a.pdf", 9, "s1")
    _ask("a.pdf", 9, "s1")
    _ask("a.pdf", 14, "s2")
    _ask("b.pdf", 14, "s3")
    _ask("b.pdf", 14, "s3")


def test_totals_count_questions():
    _seed()
    stats = analytics.get_all_analytics()
    assert stats["total_questions"] == 5
    assert stats["avg_questions_per_session"] == round(5 / 3, 1)


def test_per_project_counts_questions():
    _seed()
    projects = analytics.get_all_analytics()["projects"]
    assert projects["a.pdf"]["questions"] == 3
    assert projects["b.pdf"]["questions"] == 2


def test_busiest_hours_count_questions():
    _seed()
    peak = analytics.get_all_analytics()["peak_question_hours"]
    assert len(peak) == 24
    assert peak[9] == 2
    assert peak[14] == 3
    assert sum(peak) == 5


def test_projects_without_sessions_or_activity_have_question_counts():
    _ask("orphan.pdf", 10, session_id=None)
    projects = analytics.get_all_analytics(dataset_files=["idle.pdf"])["projects"]
    assert projects["orphan.pdf"]["questions"] == 1
    assert projects["idle.pdf"]["questions"] == 0


def test_message_fields_unchanged():
    _seed()
    stats = analytics.get_all_analytics()
    assert stats["total_messages"] == 10
    assert stats["avg_messages_per_session"] == round(10 / 3, 1)
    assert stats["peak_hours"][14] == 6
    assert stats["projects"]["a.pdf"]["messages"] == 6


def test_empty_database_has_zero_questions():
    stats = analytics.get_all_analytics()
    assert stats["total_questions"] == 0
    assert stats["avg_questions_per_session"] == 0
    assert stats["peak_question_hours"] == [0] * 24


def test_single_project_counts_questions():
    _seed()
    stats = analytics.get_project_analytics("a.pdf")
    assert stats["total_questions"] == 3
    assert stats["avg_questions_per_session"] == 1.5
    assert stats["total_messages"] == 6


def test_api_returns_question_fields(client, auth_headers):
    _seed()
    body = client.get("/api/analytics", headers=auth_headers()).json()
    assert body["total_questions"] == 5
    assert body["projects"]["a.pdf"]["questions"] == 3
    assert body["peak_question_hours"][14] == 3
    assert body["avg_questions_per_session"] == round(5 / 3, 1)
