from pathlib import Path

import pytest
from pydantic import ValidationError


def _base_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SMTP_EMAIL", "test@example.com")
    monkeypatch.setenv("SMTP_PASSWORD", "x")
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:5173")
    monkeypatch.setenv("JWT_SECRET", "s" * 64)
    monkeypatch.setenv("EXHIBITOR_EMAILS", "exhibitor@example.com")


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


EXAMPLE_PATH = Path(__file__).resolve().parents[1] / ".env.example"
VALID_REQUIRED = {
    "SMTP_EMAIL": "booth@example.com",
    "SMTP_PASSWORD": "app-password",
    "JWT_SECRET": "s" * 64,
    "EXHIBITOR_EMAILS": "exhibitor@example.com",
}


@pytest.mark.parametrize("blank", ["JWT_SECRET", "EXHIBITOR_EMAILS"])
def test_env_example_security_blanks_fail(blank):
    from dotenv import dotenv_values

    from core.config import Settings

    example = dotenv_values(EXAMPLE_PATH)
    assert example.get(blank) == "", f"{blank}= must be a required blank in .env.example"
    values = {**example, **VALID_REQUIRED, blank: ""}
    with pytest.raises(ValidationError) as exc:
        Settings(_env_file=None, **{k.lower(): v for k, v in values.items() if v is not None})
    assert blank.lower() in str(exc.value)


def test_env_example_mentions_every_setting():
    from core.config import Settings

    text = EXAMPLE_PATH.read_text("utf-8")
    missing = [name.upper() for name in Settings.model_fields if name.upper() not in text]
    assert missing == []


# --- PR 2 security settings (data-model.md, Settings table) ---

RATE_LIMIT_DEFAULTS = {
    "RATE_LIMIT_CHAT_SESSION": "10/minute",
    "RATE_LIMIT_CHAT_IP": "120/minute",
    "RATE_LIMIT_STT_SESSION": "10/minute",
    "RATE_LIMIT_STT_IP": "120/minute",
    "RATE_LIMIT_SPEAK_SESSION": "60/minute",
    "RATE_LIMIT_SPEAK_IP": "600/minute",
    "RATE_LIMIT_VISIT_SESSION": "10/minute",
    "RATE_LIMIT_VISIT_IP": "300/minute",
    "RATE_LIMIT_EXISTS_IP": "60/minute",
    "RATE_LIMIT_OTP_GENERATE_IP": "10/hour",
    "RATE_LIMIT_OTP_VERIFY_IP": "30/10minutes",
}


@pytest.mark.parametrize("value", [None, "x" * 31])
def test_jwt_secret_required_and_min_length(monkeypatch, value):
    from core.config import Settings

    _base_env(monkeypatch)
    if value is None:
        monkeypatch.delenv("JWT_SECRET")
    else:
        monkeypatch.setenv("JWT_SECRET", value)
    with pytest.raises(ValidationError) as exc:
        Settings(_env_file=None)
    assert "jwt_secret" in str(exc.value)
    if value:
        assert value not in str(exc.value)


def test_jwt_secret_not_leaked_in_repr(monkeypatch):
    from core.config import Settings

    _base_env(monkeypatch)
    secret = "topsecret-" + "z" * 40
    monkeypatch.setenv("JWT_SECRET", secret)
    settings = Settings(_env_file=None)
    assert secret not in repr(settings)
    assert settings.jwt_secret.get_secret_value() == secret


@pytest.mark.parametrize("value", [None, "", " , ", "a@b.com,not-an-email"])
def test_exhibitor_emails_invalid(monkeypatch, value):
    from core.config import Settings

    _base_env(monkeypatch)
    if value is None:
        monkeypatch.delenv("EXHIBITOR_EMAILS")
    else:
        monkeypatch.setenv("EXHIBITOR_EMAILS", value)
    with pytest.raises(ValidationError) as exc:
        Settings(_env_file=None)
    assert "exhibitor_emails" in str(exc.value)


def test_exhibitor_emails_trimmed_and_lowercased(monkeypatch):
    from core.config import Settings

    _base_env(monkeypatch)
    monkeypatch.setenv("EXHIBITOR_EMAILS", " A@B.com , c@d.org")
    settings = Settings(_env_file=None)
    assert settings.exhibitor_emails == frozenset({"a@b.com", "c@d.org"})


def test_max_upload_mb_default(monkeypatch):
    from core.config import Settings

    _base_env(monkeypatch)
    assert Settings(_env_file=None).max_upload_mb == 50


@pytest.mark.parametrize("value", ["0", "201"])
def test_max_upload_mb_bounds(monkeypatch, value):
    from core.config import Settings

    _base_env(monkeypatch)
    monkeypatch.setenv("MAX_UPLOAD_MB", value)
    with pytest.raises(ValidationError) as exc:
        Settings(_env_file=None)
    assert "max_upload_mb" in str(exc.value)


def test_stt_enabled_default(monkeypatch):
    from core.config import Settings

    _base_env(monkeypatch)
    assert Settings(_env_file=None).stt_enabled is True


def test_rate_limit_defaults(monkeypatch):
    from core.config import Settings

    _base_env(monkeypatch)
    settings = Settings(_env_file=None)
    for env, default in RATE_LIMIT_DEFAULTS.items():
        assert getattr(settings, env.lower()) == default


@pytest.mark.parametrize("variable", sorted(RATE_LIMIT_DEFAULTS))
def test_rate_limit_invalid_rejected(monkeypatch, variable):
    from core.config import Settings

    _base_env(monkeypatch)
    monkeypatch.setenv(variable, "ten per minute")
    with pytest.raises(ValidationError) as exc:
        Settings(_env_file=None)
    assert variable.lower() in str(exc.value)


# --- RAG agent settings (specs/004-rag-agent, tasks T003-T004) ---

RAG_DEFAULTS = {
    "rag_parallel": 4,
    "rag_max_waiting": 8,
    "rag_relevance_min": 0.45,
}


def test_rag_defaults(monkeypatch):
    from core.config import Settings

    _base_env(monkeypatch)
    settings = Settings(_env_file=None)
    for name, default in RAG_DEFAULTS.items():
        assert getattr(settings, name) == default
    # Measured in T026 and left out (specs/004-rag-agent/verification.md): no reranker setting.
    assert not hasattr(settings, "rag_reranker")


@pytest.mark.parametrize(
    ("variable", "value"),
    [
        ("RAG_PARALLEL", "0"),
        ("RAG_PARALLEL", "9"),
        ("RAG_PARALLEL", "four"),
        ("RAG_MAX_WAITING", "-1"),
        ("RAG_MAX_WAITING", "101"),
        ("RAG_RELEVANCE_MIN", "-0.1"),
        ("RAG_RELEVANCE_MIN", "1.5"),
    ],
)
def test_rag_invalid_rejected(monkeypatch, variable, value):
    from core.config import Settings

    _base_env(monkeypatch)
    monkeypatch.setenv(variable, value)
    with pytest.raises(ValidationError) as exc:
        Settings(_env_file=None)
    assert variable.lower() in str(exc.value)


def test_rag_values_read_from_environment(monkeypatch):
    from core.config import Settings

    _base_env(monkeypatch)
    monkeypatch.setenv("RAG_PARALLEL", "3")
    monkeypatch.setenv("RAG_MAX_WAITING", "0")
    monkeypatch.setenv("RAG_RELEVANCE_MIN", "0.42")
    settings = Settings(_env_file=None)
    assert (settings.rag_parallel, settings.rag_max_waiting) == (3, 0)
    assert settings.rag_relevance_min == 0.42


def test_visitor_address_off_by_default(monkeypatch):
    from core.config import Settings

    _base_env(monkeypatch)
    settings = Settings(_env_file=None)
    assert settings.public_url is None
    assert settings.tunnel_name is None


def test_visitor_address_read_and_tidied(monkeypatch):
    from core.config import Settings

    _base_env(monkeypatch)
    monkeypatch.setenv("PUBLIC_URL", " https://Lumira.Example.com/ ")
    monkeypatch.setenv("TUNNEL_NAME", "lumira-booth")
    settings = Settings(_env_file=None)
    assert settings.public_url == "https://lumira.example.com"
    assert settings.tunnel_name == "lumira-booth"


def test_blank_visitor_address_means_none(monkeypatch):
    from core.config import Settings

    _base_env(monkeypatch)
    monkeypatch.setenv("PUBLIC_URL", "")
    monkeypatch.setenv("TUNNEL_NAME", " ")
    settings = Settings(_env_file=None)
    assert (settings.public_url, settings.tunnel_name) == (None, None)


@pytest.mark.parametrize(
    "value",
    [
        "http://lumira.example.com",  # phones only allow the microphone over https
        "lumira.example.com",
        "https://",
        "https://lumira.example.com/chat",
        "https://lumira.example.com?project=x",
        "https://lumira.example.com#top",
        "https://user@lumira.example.com",
        "https://lumira example.com",
    ],
)
def test_public_url_must_be_an_https_address(monkeypatch, value):
    from core.config import Settings

    _base_env(monkeypatch)
    monkeypatch.setenv("PUBLIC_URL", value)
    with pytest.raises(ValidationError) as exc:
        Settings(_env_file=None)
    assert "public_url" in str(exc.value)


@pytest.mark.parametrize("value", ["two words", "../escape", "a/b", "x" * 65, "-starts-with-dash"])
def test_tunnel_name_is_a_plain_name(monkeypatch, value):
    from core.config import Settings

    _base_env(monkeypatch)
    monkeypatch.setenv("TUNNEL_NAME", value)
    with pytest.raises(ValidationError) as exc:
        Settings(_env_file=None)
    assert "tunnel_name" in str(exc.value)
