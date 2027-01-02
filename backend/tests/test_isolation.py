"""Guard: no test may read or write the real Dataset folder, analytics database or .env."""

from pathlib import Path


def _inside(path: str | Path, root: Path) -> bool:
    return Path(path).resolve().is_relative_to(root.resolve())


def test_storage_is_redirected_to_tmp(tmp_path):
    import analytics
    from routes import analytics_routes, chat, files

    assert _inside(files._get_upload_dir(), tmp_path)
    assert _inside(analytics_routes._DATASET_DIR, tmp_path)
    assert _inside(chat._BASE_DIR, tmp_path)
    assert _inside(analytics.DB_PATH, tmp_path)
    db_file = analytics._get_conn().execute("PRAGMA database_list").fetchone()[2]
    assert _inside(db_file, tmp_path)


def test_settings_never_read_the_env_file(settings_env):
    """backend/.env holds the owner's real address and tunnel; tests must not see it."""
    from core.config import Settings, StorageSettings, get_settings

    assert Settings.model_config["env_file"] is None
    assert StorageSettings.model_config["env_file"] is None
    settings = get_settings()
    assert settings.public_url is None
    assert settings.tunnel_name is None


def test_analytics_tables_exist_in_tmp_db():
    import analytics

    tables = {
        row[0]
        for row in analytics._get_conn().execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )
    }
    assert "sessions" in tables
