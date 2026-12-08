from pathlib import Path

import pytest
from pydantic import ValidationError


def _base_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SMTP_EMAIL", "test@example.com")
    monkeypatch.setenv("SMTP_PASSWORD", "x")
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:5173")


def test_cors_origins_trimmed_and_empty_dropped(monkeypatch):
    from core.config import Settings

    _base_env(monkeypatch)
    monkeypatch.setenv("CORS_ORIGINS", "http://a:5173, http://b:8000,")
    settings = Settings(_env_file=None)
    assert settings.cors_origins == ["http://a:5173", "http://b:8000"]


def test_cors_origin_must_be_http(monkeypatch):
    from core.config import Settings

    _base_env(monkeypatch)
    monkeypatch.setenv("CORS_ORIGINS", "ftp://x")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_missing_smtp_names_variable(monkeypatch):
    from core.config import Settings

    _base_env(monkeypatch)
    monkeypatch.delenv("SMTP_EMAIL")
    with pytest.raises(ValidationError) as exc:
        Settings(_env_file=None)
    assert "smtp_email" in str(exc.value)


def test_smtp_password_not_leaked_in_repr(monkeypatch):
    from core.config import Settings

    _base_env(monkeypatch)
    monkeypatch.setenv("SMTP_PASSWORD", "hunter2")
    settings = Settings(_env_file=None)
    assert "hunter2" not in repr(settings)
    assert settings.smtp_password.get_secret_value() == "hunter2"


def test_ensure_data_dirs_creates_tree(settings_env: Path):
    from core.config import ensure_data_dirs, get_settings

    settings = get_settings()
    assert not settings.data_dir.exists()
    ensure_data_dirs(settings)
    assert settings.data_dir.is_dir()
    assert settings.log_dir.is_dir()


def test_db_path_under_data_dir(settings_env: Path):
    from core.config import get_settings

    settings = get_settings()
    assert settings.data_dir == settings_env / "data"
    assert settings.db_path == settings.data_dir / "lumira.db"


def test_cors_origins_empty_rejected(monkeypatch):
    from core.config import Settings

    _base_env(monkeypatch)
    monkeypatch.setenv("CORS_ORIGINS", " , ")
    with pytest.raises(ValidationError) as exc:
        Settings(_env_file=None)
    assert "cors_origins" in str(exc.value)


@pytest.mark.parametrize("variable", ["SMTP_EMAIL", "SMTP_PASSWORD"])
def test_empty_smtp_value_rejected(monkeypatch, variable):
    from core.config import Settings

    _base_env(monkeypatch)
    monkeypatch.setenv(variable, "")
    with pytest.raises(ValidationError) as exc:
        Settings(_env_file=None)
    assert variable.lower() in str(exc.value)


def test_env_example_placeholders_fail_validation():
    from dotenv import dotenv_values

    from core.config import Settings

    example = dotenv_values(Path(__file__).resolve().parents[1] / ".env.example")
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{k.lower(): v for k, v in example.items() if v is not None})
