"""What billing needs to hear: terms nobody is enrolled in, and until when a family that
left had its lessons.

Upgrades a database with data: enrolments ended when their family was marked left get
the day it left as their end date (families still left and not erased). Every ended
enrolment with an end date forgets what was last published, so the next sync-lessons says
it again: billing dropped the end date it was sent before it stored one.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Of school.term_changed: the version and the last state published.
    op.add_column(
        "terms",
        sa.Column("event_version", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("terms", sa.Column("published", postgresql.JSONB(), nullable=True))
    op.execute(
        """
        UPDATE enrolments
        SET end_date = (families.left_at AT TIME ZONE 'Europe/Prague')::date
        FROM students
        JOIN families ON families.id = students.family_id
        WHERE students.id = enrolments.student_id
          AND enrolments.status = 'ended'
          AND enrolments.end_date IS NULL
          AND families.status = 'left'
          AND families.erased_at IS NULL
          AND families.left_at IS NOT NULL
        """
    )
    op.execute(
        "UPDATE enrolments SET published = NULL WHERE status = 'ended' AND end_date IS NOT NULL"
    )
