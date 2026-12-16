import logging
import threading
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def no_env_file(monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings see only what a test sets, never backend/.env (the owner's real address and
    tunnel live there). A test that wants a file passes _env_file explicitly."""
    from core.config import Settings, StorageSettings

    for settings_class in (Settings, StorageSettings):
        monkeypatch.setitem(settings_class.model_config, "env_file", None)


@pytest.fixture
def settings_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[Path]:
    """Minimal valid environment with an isolated data dir; yields tmp_path."""
    from core import config  # lazy: keeps collection working before core exists
    from db import engine

    monkeypatch.setenv("SMTP_EMAIL", "test@example.com")
    monkeypatch.setenv("SMTP_PASSWORD", "x")
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:5173")
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("JWT_SECRET", "t" * 64)
    monkeypatch.setenv("EXHIBITOR_EMAILS", "exhibitor@example.com")
    monkeypatch.setenv("STT_ENABLED", "false")
    monkeypatch.delenv("PUBLIC_URL", raising=False)
    monkeypatch.delenv("TUNNEL_NAME", raising=False)
    config.get_settings.cache_clear()
    engine.get_engine.cache_clear()
    yield tmp_path
    if engine.get_engine.cache_info().currsize:
        engine.get_engine().dispose()  # release the SQLite file before tmp_path cleanup
    engine.get_engine.cache_clear()
    config.get_settings.cache_clear()


@pytest.fixture
def restore_root_logger() -> Iterator[None]:
    """Undo handlers added by configure_logging (create_app calls it)."""
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    yield
    for handler in root.handlers:
        if handler not in handlers:
            handler.close()
    root.handlers[:] = handlers
    root.setLevel(level)


@pytest.fixture(autouse=True)
def isolated_storage(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[Path]:
    """Point every legacy storage path at tmp_path, for every test; yields the Dataset dir."""
    import analytics
    from routes import analytics_routes, chat, files

    dataset = tmp_path / "Dataset"
    dataset.mkdir()
    monkeypatch.setattr(files, "_get_upload_dir", lambda: str(dataset))
    monkeypatch.setattr(analytics_routes, "_DATASET_DIR", str(dataset))
    monkeypatch.setattr(chat, "_BASE_DIR", str(tmp_path))
    monkeypatch.setattr(analytics, "DB_PATH", str(tmp_path / "analytics.db"))
    # The connection is cached per thread, and the test client reuses worker threads, so a
    # fresh thread-local drops every cached connection (they close when garbage collected).
    monkeypatch.setattr(analytics, "_local", threading.local())
    # analytics.py creates its tables at import, in the real database only.
    analytics.init_db()
    yield dataset
    conn = getattr(analytics._local, "conn", None)
    if conn is not None:
        conn.close()


@pytest.fixture
def app(settings_env: Path, restore_root_logger: None):
    from core.config import get_settings
    from main import create_app

    return create_app(get_settings())


@pytest.fixture
def client(app):
    from fastapi.testclient import TestClient

    return TestClient(app)


@pytest.fixture
def make_token(settings_env: Path) -> Callable[..., str]:
    import jwt

    from core.config import get_settings

    def _make(
        email: str, *, exp_delta: timedelta = timedelta(hours=12), secret: str | None = None
    ) -> str:
        now = datetime.now(UTC)
        payload = {
            "sub": email,
            "iat": int(now.timestamp()),
            "exp": int((now + exp_delta).timestamp()),
        }
        key = secret or get_settings().jwt_secret.get_secret_value()
        return jwt.encode(payload, key, algorithm="HS256")

    return _make


@pytest.fixture
def auth_headers(make_token: Callable[..., str]) -> Callable[..., dict[str, str]]:
    def _headers(email: str = "exhibitor@example.com") -> dict[str, str]:
        return {"Authorization": f"Bearer {make_token(email)}"}

    return _headers


@pytest.fixture(autouse=True)
def reset_rate_limits() -> Iterator[None]:
    """Rate-limit counters live in process memory; start every test from zero."""
    from core.ratelimit import limiter

    limiter.reset()
    yield
    limiter.reset()


class Queued(list):
    """Projects queued for preparing; `real` is the real cache.prepare_soon."""

    real: Callable[[str], None]


@pytest.fixture(autouse=True)
def prepared(monkeypatch: pytest.MonkeyPatch) -> Iterator[Queued]:
    """Every test starts with no cached answers and the default crowd limits, and nothing is
    prepared in the background: the projects queued for preparing are recorded instead."""
    from core.config import Settings
    from rag import cache, slots

    queued = Queued()
    queued.real = cache.prepare_soon
    monkeypatch.setattr(cache, "prepare_soon", queued.append)
    cache.clear()
    fields = Settings.model_fields
    slots.configure(fields["rag_parallel"].default, fields["rag_max_waiting"].default)
    yield queued
    cache.clear()


class FakeEmbedder:
    """Bag-of-words vectors: same words, same direction. No model download in tests."""

    def _vector(self, text: str):
        import hashlib
        import re

        import numpy as np

        from rag.store import DIMENSIONS

        vector = np.zeros(DIMENSIONS, dtype=np.float32)
        for word in re.findall(r"[a-z0-9]+", text.lower()):
            vector[int(hashlib.md5(word.encode()).hexdigest(), 16) % DIMENSIONS] += 1.0  # noqa: S324
        return vector

    def passage_embed(self, texts):
        return [self._vector(text) for text in texts]

    def query_embed(self, query):
        return [self._vector(query)]


@pytest.fixture(autouse=True)
def fake_embedder(monkeypatch: pytest.MonkeyPatch) -> FakeEmbedder:
    """Every test gets the fake; rag.store never loads the real model under pytest."""
    from rag import store

    fake = FakeEmbedder()
    monkeypatch.setattr(store, "_embedder", fake)
    store.forget_all()
    return fake


@pytest.fixture
def migrated_db(settings_env: Path) -> Path:
    """settings_env plus `alembic upgrade head` on its database."""
    from alembic import command
    from alembic.config import Config

    command.upgrade(Config(str(Path(__file__).resolve().parents[1] / "alembic.ini")), "head")
    return settings_env
