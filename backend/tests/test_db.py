from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

BACKEND = Path(__file__).resolve().parents[1]


def test_engine_enables_wal_and_foreign_keys(tmp_path):
    from db.engine import create_db_engine

    engine = create_db_engine(tmp_path / "t.db")
    with engine.connect() as conn:
        assert conn.execute(text("PRAGMA journal_mode")).scalar() == "wal"
        assert conn.execute(text("PRAGMA foreign_keys")).scalar() == 1
        assert conn.execute(text("PRAGMA busy_timeout")).scalar() == 5000
    engine.dispose()


def _alembic(tmp_path):
    from alembic.config import Config

    url = f"sqlite:///{(tmp_path / 'm.db').as_posix()}"
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "db" / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg, url


def test_alembic_upgrade_head_creates_version_table(tmp_path):
    from alembic import command

    cfg, url = _alembic(tmp_path)
    command.upgrade(cfg, "head")

    engine = create_engine(url)
    with engine.connect() as conn:
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0003"
    engine.dispose()


OTP_COLUMNS = {"id", "email", "otp_hash", "created_at", "expires_at", "attempts", "consumed_at"}


def test_migration_0002_creates_otps_and_downgrades(tmp_path):
    from alembic import command
    from sqlalchemy import inspect

    cfg, url = _alembic(tmp_path)
    command.upgrade(cfg, "head")
    engine = create_engine(url)
    inspector = inspect(engine)
    assert {c["name"] for c in inspector.get_columns("otps")} == OTP_COLUMNS
    assert inspector.get_pk_constraint("otps")["constrained_columns"] == ["id"]
    nullable = {c["name"]: c["nullable"] for c in inspector.get_columns("otps")}
    assert nullable["consumed_at"] is True
    assert not any(nullable[c] for c in OTP_COLUMNS - {"consumed_at"})
    indexed = {tuple(ix["column_names"]) for ix in inspector.get_indexes("otps")}
    assert {("email",), ("created_at",)} <= indexed
    engine.dispose()

    command.downgrade(cfg, "0001")  # through 0003 and 0002
    engine = create_engine(url)
    assert not inspect(engine).has_table("otps")
    with engine.connect() as conn:
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0001"
    engine.dispose()


# --- 0003: the search index (specs/004-rag-agent, T007) ---


def test_migration_0003_creates_the_search_index(tmp_path):
    from alembic import command
    from sqlalchemy import inspect

    cfg, url = _alembic(tmp_path)
    command.upgrade(cfg, "head")
    engine = create_engine(url)
    inspector = inspect(engine)
    assert {c["name"] for c in inspector.get_columns("documents")} == {
        "id",
        "project",
        "sha256",
        "status",
        "title",
        "page_count",
        "char_count",
        "error",
        "created_at",
    }
    assert {c["name"] for c in inspector.get_columns("passages")} == {
        "id",
        "document_id",
        "project",
        "ord",
        "section",
        "page_start",
        "page_end",
        "text",
        "lines",
        "context_header",
        "embedding",
    }
    indexes = {ix["name"]: ix for ix in inspector.get_indexes("documents")}
    assert indexes["ux_documents_active"]["unique"]
    with engine.connect() as conn:
        names = {row[0] for row in conn.execute(text("SELECT name FROM sqlite_master"))}
    assert {"passages_fts", "passages_ai", "passages_ad", "passages_au"} <= names
    engine.dispose()

    command.downgrade(cfg, "0002")
    engine = create_engine(url)
    assert not inspect(engine).has_table("documents")
    assert not inspect(engine).has_table("passages_fts")
    engine.dispose()


def test_only_one_active_document_per_project(tmp_path):
    import sqlalchemy as sa
    from alembic import command

    cfg, url = _alembic(tmp_path)
    command.upgrade(cfg, "head")
    engine = create_engine(url)
    row = (
        "INSERT INTO documents (project, sha256, status, title, page_count, char_count, "
        "created_at) VALUES ('A.pdf', :sha, :status, 'A', 1, 1, '2026-01-01')"
    )
    with engine.begin() as conn:
        conn.execute(text(row), {"sha": "1", "status": "active"})
        conn.execute(text(row), {"sha": "2", "status": "replaced"})
    with pytest.raises(sa.exc.IntegrityError), engine.begin() as conn:
        conn.execute(text(row), {"sha": "3", "status": "active"})
    engine.dispose()


def test_fts_follows_passage_inserts_and_deletes(tmp_path):
    from alembic import command

    cfg, url = _alembic(tmp_path)
    command.upgrade(cfg, "head")
    engine = create_engine(url)
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO documents (id, project, sha256, status, title, page_count, "
                "char_count, created_at) VALUES (1, 'A.pdf', 'x', 'active', 'A', 1, 1, '2026')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO passages (id, document_id, project, ord, section, page_start, "
                "page_end, text, lines, context_header, embedding) VALUES (7, 1, 'A.pdf', 0, '', "
                "1, 1, 'gunshots in the forest', '[]', 'A', x'00')"
            )
        )
    match = "SELECT rowid FROM passages_fts WHERE passages_fts MATCH 'gunshot'"  # porter stems
    with engine.connect() as conn:
        assert conn.execute(text(match)).scalar() == 7
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM passages WHERE id = 7"))
    with engine.connect() as conn:
        assert conn.execute(text(match)).scalar() is None
    engine.dispose()
