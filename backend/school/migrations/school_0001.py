"""school: event tables"""

from common.event_tables_v1 import create_event_tables

revision = "school_0001"
down_revision = None


def upgrade() -> None:
    create_event_tables()
