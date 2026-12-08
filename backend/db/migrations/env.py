"""Alembic environment: migrates the Lumira SQLite database."""

import logging

from alembic import context
from sqlalchemy import create_engine, pool

import db.models  # noqa: F401  (registers tables on Base.metadata)
from core.config import StorageSettings, ensure_data_dirs
from db.base import Base
from db.engine import create_db_engine

config = context.config
target_metadata = Base.metadata

if not logging.getLogger().handlers:  # CLI run: show "Running upgrade" lines
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")


def _url() -> str | None:
    return config.get_main_option("sqlalchemy.url")


def run_migrations_offline() -> None:
    url = _url() or f"sqlite:///{StorageSettings().db_path.as_posix()}"
    context.configure(
        url=url, target_metadata=target_metadata, literal_binds=True, render_as_batch=True
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    url = _url()
    if url:
        engine = create_engine(url, poolclass=pool.NullPool)
    else:
        storage = StorageSettings()  # migrations need only the data dir, not credentials
        ensure_data_dirs(storage)
        engine = create_db_engine(storage.db_path)
    try:
        with engine.connect() as connection:
            context.configure(
                connection=connection, target_metadata=target_metadata, render_as_batch=True
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
