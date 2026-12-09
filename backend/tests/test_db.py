from pathlib import Path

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
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0002"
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

    command.downgrade(cfg, "0001")
    engine = create_engine(url)
    assert not inspect(engine).has_table("otps")
    with engine.connect() as conn:
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0001"
    engine.dispose()
