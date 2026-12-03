"""Helpers for integration tests against real PostgreSQL and NATS (compose.test.yaml)."""

import uuid
from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from sqlalchemy import MetaData, create_engine, select, text

from common import auth
from common.config import local_database_server
from common.db import Database
from common.events import handle_once
from common.models import Shared

KEY = Ed25519PrivateKey.generate()


def fresh_database(prefix: str, migrations: str | None = None, metadata: MetaData | None = None):
    """A new empty database, upgraded by the service's migrations."""
    name = f"t_{prefix}_{uuid.uuid4().hex[:8]}"
    admin = create_engine(f"{local_database_server()}/postgres", isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f'CREATE DATABASE "{name}"'))
    admin.dispose()
    url = f"{local_database_server()}/{name}"
    engine = create_engine(url)
    with engine.begin() as connection:
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS btree_gist"))
    engine.dispose()
    if migrations:
        from alembic import command
        from alembic.config import Config

        config = Config()
        config.set_main_option("script_location", migrations)
        config.set_main_option("sqlalchemy.url", url)
        command.upgrade(config, "head")
    db = Database(url)
    if metadata is not None and not migrations:
        metadata.create_all(db.engine)
    return db


def reset(db: Database, metadata: MetaData) -> None:
    tables = ", ".join(f'"{t.name}"' for t in metadata.sorted_tables)
    with db.engine.begin() as connection:
        connection.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


def headers(role: str, **claims: Any) -> dict[str, str]:
    identity = auth.Identity(
        account_id=claims.pop("account_id", str(uuid.uuid4())), role=role, **claims
    )
    return {auth.HEADER: auth.sign(identity, KEY), "X-Requested-With": "test"}


def published(db: Database, shared: Shared, name: str | None = None) -> list[dict[str, Any]]:
    """The data of events stored for publishing, oldest first."""
    with db.transaction() as session:
        query = select(shared.outbox).order_by(shared.outbox.c.seq)
        rows = session.execute(query).mappings()
        return [dict(r["data"]) for r in rows if name is None or r["name"] == name]


def deliver(
    db: Database,
    shared: Shared,
    handler,
    name: str,
    data: dict[str, Any],
    *,
    event_id: str | None = None,
    key: str | None = None,
    version: int | None = None,
) -> None:
    """Hands an event to a consumer the way the bus does, without NATS."""
    message = {
        "id": event_id or str(uuid.uuid4()),
        "name": name,
        "occurred_at": "2026-01-01T00:00:00+00:00",
        "data": data,
        "object_key": key,
        "version": version,
    }
    handle_once(db, shared, "test", message, handler)
