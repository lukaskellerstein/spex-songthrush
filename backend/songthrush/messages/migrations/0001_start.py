"""The common tables."""

from songthrush.common.schema import create_common_tables

revision = "messages_0001"
down_revision = None


def upgrade() -> None:
    create_common_tables()
