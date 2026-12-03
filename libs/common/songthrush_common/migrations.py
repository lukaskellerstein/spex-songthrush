"""Run Alembic at service start, and the frozen outbox/inbox tables."""

import sqlalchemy as sa
from alembic import command, context
from alembic.config import Config
from sqlalchemy.dialects import postgresql

_LOCK = "songthrush:migrations"


def run_migrations(database_url: str, migrations_dir: str) -> None:
    """Upgrade to head, holding an advisory lock so concurrent starts take turns."""
    engine = sa.create_engine(database_url, poolclass=sa.pool.NullPool)
    try:
        with engine.connect() as lock_connection:
            lock_connection.execute(
                sa.text("SELECT pg_advisory_lock(hashtextextended(:k, 0))"), {"k": _LOCK}
            )
            # Closing this connection releases the lock.
            with engine.connect() as connection:
                config = Config()
                config.set_main_option("script_location", migrations_dir)
                config.attributes["connection"] = connection
                command.upgrade(config, "head")
                connection.commit()
    finally:
        engine.dispose()


def run_env() -> None:
    """The whole body of every service's `migrations/env.py`."""
    context.configure(connection=context.config.attributes["connection"])
    with context.begin_transaction():
        context.run_migrations()


def create_outbox_inbox(op) -> None:
    """Used by every service's revision 0001.

    FROZEN: applied databases already have exactly this. A change to these tables is a
    new revision in each service, never an edit here.
    """
    op.create_table(
        "outbox",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("seq", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("type", sa.Text(), nullable=False),
        sa.Column("data", postgresql.JSONB(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_outbox"),
    )
    op.create_index(
        "ix_outbox_pending", "outbox", ["seq"], postgresql_where=sa.text("published_at IS NULL")
    )
    op.create_table(
        "inbox",
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("type", sa.Text(), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("event_id", name="pk_inbox"),
    )
