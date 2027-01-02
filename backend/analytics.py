"""
analytics.py — Lightweight SQLite-backed analytics for Lumira.
Tracks visitor sessions, messages, and provides aggregate stats.

Each chat logs two rows in `messages`: the visitor's question (role "user") and Lumira's
answer (role "ai"). The `*questions*` figures count only the questions; the `*messages*`
figures count both rows and are kept for older callers.
"""

import sqlite3
import os
import threading
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "analytics.db")

_local = threading.local()


def _get_conn() -> sqlite3.Connection:
    """Get a thread-local SQLite connection."""
    if not hasattr(_local, "conn") or _local.conn is None:
        _local.conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        _local.conn.row_factory = sqlite3.Row
        _local.conn.execute("PRAGMA journal_mode=WAL")
    return _local.conn


def init_db():
    """Create tables if they don't exist."""
    conn = _get_conn()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS sessions (
            id TEXT PRIMARY KEY,
            project TEXT NOT NULL,
            started_at TEXT NOT NULL,
            last_active TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT,
            project TEXT NOT NULL,
            role TEXT NOT NULL,
            timestamp TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_sessions_project ON sessions(project);
        CREATE INDEX IF NOT EXISTS idx_messages_project ON messages(project);
        CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id);
        CREATE INDEX IF NOT EXISTS idx_messages_timestamp ON messages(timestamp);
    """)
    conn.commit()


# ---------- SESSION TRACKING ----------

def start_session(session_id: str, project: str):
    """Record a new visitor session."""
    now = datetime.utcnow().isoformat()
    conn = _get_conn()
    conn.execute(
        "INSERT OR IGNORE INTO sessions (id, project, started_at, last_active) VALUES (?, ?, ?, ?)",
        (session_id, project, now, now)
    )
    conn.commit()


def heartbeat_session(session_id: str):
    """Update the last_active timestamp for a session."""
    now = datetime.utcnow().isoformat()
    conn = _get_conn()
    conn.execute(
        "UPDATE sessions SET last_active = ? WHERE id = ?",
        (now, session_id)
    )
    conn.commit()


# ---------- MESSAGE LOGGING ----------

def log_message(session_id: str | None, project: str, role: str):
    """Record a single message event (user or ai)."""
    now = datetime.utcnow().isoformat()
    conn = _get_conn()
    conn.execute(
        "INSERT INTO messages (session_id, project, role, timestamp) VALUES (?, ?, ?, ?)",
        (session_id, project, role, now)
    )
    conn.commit()


# ---------- ANALYTICS QUERIES ----------

QUESTION_ROLE = "user"


def _per_session(count: int, sessions: int) -> float:
    return round(count / sessions, 1) if sessions > 0 else 0


def _hours(conn: sqlite3.Connection, role: str | None = None) -> list[int]:
    """Rows per UTC hour of the day (24 slots), of one role or of every role."""
    hours = [0] * 24
    rows = conn.execute("""
        SELECT CAST(strftime('%H', timestamp) AS INTEGER) as hour, COUNT(*) as cnt
        FROM messages
        WHERE ? IS NULL OR role = ?
        GROUP BY hour
    """, (role, role)).fetchall()
    for r in rows:
        hours[r["hour"]] = r["cnt"]
    return hours

def get_project_analytics(project: str) -> dict:
    """Get analytics for a single project."""
    conn = _get_conn()

    # Visitor count
    row = conn.execute(
        "SELECT COUNT(*) as cnt FROM sessions WHERE project = ?", (project,)
    ).fetchone()
    total_visitors = row["cnt"] if row else 0

    # Message and question counts
    row = conn.execute(
        "SELECT COUNT(*) as cnt, COALESCE(SUM(role = ?), 0) as questions"
        " FROM messages WHERE project = ?",
        (QUESTION_ROLE, project),
    ).fetchone()
    total_messages = row["cnt"]
    total_questions = row["questions"]

    # Avg session duration (seconds)
    row = conn.execute("""
        SELECT AVG(
            (julianday(last_active) - julianday(started_at)) * 86400
        ) as avg_dur
        FROM sessions
        WHERE project = ?
          AND last_active != started_at
    """, (project,)).fetchone()
    avg_duration = round(row["avg_dur"]) if row and row["avg_dur"] else 0

    return {
        "project": project,
        "total_visitors": total_visitors,
        "total_messages": total_messages,
        "avg_messages_per_session": _per_session(total_messages, total_visitors),
        "total_questions": total_questions,
        "avg_questions_per_session": _per_session(total_questions, total_visitors),
        "avg_session_duration_sec": avg_duration,
    }


def get_all_analytics(dataset_files: list[str] | None = None) -> dict:
    """Get aggregated analytics across all projects + per-project breakdown.

    Args:
        dataset_files: Optional list of all dataset filenames on disk.
                       If provided, projects with zero activity are also included.
    """
    conn = _get_conn()

    # Overall stats
    total_visitors = conn.execute("SELECT COUNT(*) as cnt FROM sessions").fetchone()["cnt"]
    row = conn.execute(
        "SELECT COUNT(*) as cnt, COALESCE(SUM(role = ?), 0) as questions FROM messages",
        (QUESTION_ROLE,),
    ).fetchone()
    total_messages = row["cnt"]
    total_questions = row["questions"]

    row = conn.execute("""
        SELECT AVG(
            (julianday(last_active) - julianday(started_at)) * 86400
        ) as avg_dur
        FROM sessions
        WHERE last_active != started_at
    """).fetchone()
    avg_duration = round(row["avg_dur"]) if row and row["avg_dur"] else 0

    # Per-project breakdown: every project with sessions or messages, then every dataset
    # file (even those with zero activity).
    projects = {}
    for pr in conn.execute("SELECT project, COUNT(*) as visitors FROM sessions GROUP BY project"):
        projects[pr["project"]] = {"visitors": pr["visitors"], "messages": 0, "questions": 0}
    for mr in conn.execute(
        "SELECT project, COUNT(*) as cnt, SUM(role = ?) as questions"
        " FROM messages GROUP BY project",
        (QUESTION_ROLE,),
    ):
        entry = projects.setdefault(mr["project"], {"visitors": 0})
        entry["messages"] = mr["cnt"]
        entry["questions"] = mr["questions"]
    for fname in dataset_files or []:
        projects.setdefault(fname, {"visitors": 0, "messages": 0, "questions": 0})

    return {
        "total_visitors": total_visitors,
        "total_messages": total_messages,
        "avg_messages_per_session": _per_session(total_messages, total_visitors),
        "total_questions": total_questions,
        "avg_questions_per_session": _per_session(total_questions, total_visitors),
        "avg_session_duration_sec": avg_duration,
        "peak_hours": _hours(conn),
        "peak_question_hours": _hours(conn, QUESTION_ROLE),
        "projects": projects,
    }


# ---------- CLEAR ALL ----------

def clear_all_analytics():
    """Wipe all sessions and messages — hard reset to zero."""
    conn = _get_conn()
    conn.execute("DELETE FROM messages")
    conn.execute("DELETE FROM sessions")
    conn.commit()


# Initialize DB on import
init_db()
