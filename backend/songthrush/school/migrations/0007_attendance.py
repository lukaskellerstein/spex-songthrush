"""When a parent excused a student from a lesson."""

import sqlalchemy as sa
from alembic import op

revision = "school_0007"
down_revision = "school_0006"


def upgrade() -> None:
    op.add_column("lesson_students", sa.Column("excused_at", sa.Float(precision=53)))


def downgrade() -> None:
    op.drop_column("lesson_students", "excused_at")
