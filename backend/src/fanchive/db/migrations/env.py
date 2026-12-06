"""Alembic environment. The database URL comes from DATABASE_URL, never from a file."""

from __future__ import annotations

from logging.config import fileConfig

from alembic import context

from fanchive.db.engine import NoDatabaseUrl, database_url, make_engine
from fanchive.db.tables import Base

config = context.config
# Tests pass configure_logger=False: fileConfig would disable loggers made before it.
if config.config_file_name is not None and config.attributes.get("configure_logger", True):
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_offline() -> None:
    """`alembic upgrade head --sql`: print the SQL for Postgres, connect to nothing."""
    context.configure(
        dialect_name="postgresql",
        target_metadata=target_metadata,
        literal_binds=True,
        transaction_per_migration=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_online() -> None:
    try:
        url = config.attributes.get("database_url") or database_url()
    except NoDatabaseUrl as exc:
        raise SystemExit(str(exc)) from None
    engine = make_engine(url)
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            transaction_per_migration=True,
        )
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_offline()
else:
    run_online()
