"""Shared body of every service's migrations/env.py."""

from alembic import context
from sqlalchemy import MetaData, create_engine, text

from common.config import load_settings


def run(service: str, metadata: MetaData, extensions: tuple[str, ...] = ()) -> None:
    url = context.config.get_main_option("sqlalchemy.url") or load_settings(service).database_url
    engine = create_engine(url)
    with engine.begin() as connection:
        for extension in extensions:
            connection.execute(text(f'CREATE EXTENSION IF NOT EXISTS "{extension}"'))
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=metadata)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()
