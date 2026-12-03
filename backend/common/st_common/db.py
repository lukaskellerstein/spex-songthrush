"""Database access and the three tables every service has for its own plumbing."""
import uuid
from collections.abc import Iterator

from sqlalchemy import (
    JSON, BigInteger, Column, DateTime, Integer, MetaData, String, Table, create_engine, func, text,
)
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import env

NAMING = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s",
    "pk": "pk_%(table_name)s",
}


def new_id() -> str:
    return str(uuid.uuid4())


def make_base() -> type[DeclarativeBase]:
    """A declarative base with the plumbing tables: outbox, inbox, revoked accounts."""

    class Base(DeclarativeBase):
        metadata = MetaData(naming_convention=NAMING)

    Table(
        "outbox", Base.metadata,
        Column("seq", BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True),
        Column("event_id", String(36), nullable=False, unique=True),
        Column("type", String(100), nullable=False),
        Column("data", JSON, nullable=False),
        Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
        Column("published_at", DateTime(timezone=True)),
    )
    Table(
        "processed_events", Base.metadata,
        Column("event_id", String(36), primary_key=True),
        Column("processed_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    )
    Table(
        "revoked_accounts", Base.metadata,
        Column("account_id", String(36), primary_key=True),
    )
    return Base


_factory: sessionmaker | None = None


def init_db(base: type[DeclarativeBase], url: str | None = None) -> None:
    global _factory
    engine = create_engine(url or env("DATABASE_URL"), pool_pre_ping=True)
    _factory = sessionmaker(engine, expire_on_commit=False)
    _bases[0] = base


_bases: list = [None]


def metadata() -> MetaData:
    return _bases[0].metadata


def table(name: str) -> Table:
    return metadata().tables[name]


def session() -> Session:
    assert _factory is not None, "init_db was not called"
    return _factory()


def get_db() -> Iterator[Session]:
    """One transaction for each request: commit if the handler succeeds.

    Use as `Depends(get_db, scope="function")` so that the commit happens before the answer leaves.
    """
    with session() as db:
        yield db
        db.commit()


def lock(db: Session, key: int) -> None:
    """Serialise writers until the end of the transaction (timetable, invoice numbers)."""
    if db.get_bind().dialect.name != "postgresql":
        return  # the tests' SQLite allows one writer at a time anyway
    db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": key})
