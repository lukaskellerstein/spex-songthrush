"""Helpers for service tests (used only by tests).

`TEST_DATABASE_URL` points at a throwaway Postgres server; each suite gets its own
database on it, recreated from nothing.
"""

import os
import uuid

from sqlalchemy import create_engine, make_url, select, text

from . import auth, clock, csrf
from .config import DEV_INTERNAL_TOKEN_SECRET
from .consumer import Subscription, process
from .db import Database
from .events import Envelope
from .outbox import OutboxMessage

UNREACHABLE_NATS = "nats://127.0.0.1:1"
CSRF_HEADERS = {csrf.HEADER: csrf.VALUE}


def fresh_database(name: str) -> str:
    """Drop and create database `name`; returns its URL."""
    server = make_url(os.environ["TEST_DATABASE_URL"])
    admin = create_engine(server, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        connection.execute(text(f'CREATE DATABASE "{name}"'))
    admin.dispose()
    return server.set(database=name).render_as_string(hide_password=False)


def clean_tables(db: Database) -> None:
    with db.engine.begin() as connection:
        tables = connection.scalars(
            text(
                "SELECT tablename FROM pg_tables "
                "WHERE schemaname = 'public' AND tablename <> 'alembic_version'"
            )
        ).all()
        if tables:
            quoted = ", ".join(f'"{table}"' for table in tables)
            connection.execute(text(f"TRUNCATE {quoted} CASCADE"))


def headers(
    role: str,
    user_id: uuid.UUID | str | None = None,
    family_id: uuid.UUID | str | None = None,
    name: str = "Test",
    secret: str = DEV_INTERNAL_TOKEN_SECRET,
) -> dict[str, str]:
    """What the gateway and the web client would send for such a user."""
    token = auth.issue_token(
        secret,
        sub=str(user_id or uuid.uuid4()),
        role=role,
        name=name,
        family_id=str(family_id) if family_id else None,
    )
    return {auth.TOKEN_HEADER: token, **CSRF_HEADERS}


def published(db: Database, event_type: str | None = None) -> list[Envelope]:
    """The events in the outbox, oldest first."""
    query = select(OutboxMessage).order_by(OutboxMessage.seq)
    if event_type:
        query = query.where(OutboxMessage.type == event_type)
    with db.session() as session:
        return [Envelope(r.id, r.type, r.occurred_at, r.data) for r in session.scalars(query)]


def envelope(event_type: str, data: dict, event_id: uuid.UUID | None = None) -> Envelope:
    return Envelope(event_id or uuid.uuid4(), event_type, clock.now(), data)


def deliver(db: Database, subscriptions: list[Subscription], message: Envelope) -> bool:
    """Hand an event to its subscriber as the consumer would; False if already handled."""
    subscription = next(s for s in subscriptions if s.event_type == message.type)
    return process(db, subscription, message)
