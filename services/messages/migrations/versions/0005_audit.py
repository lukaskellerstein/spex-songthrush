"""Audit batch B: the instrument of an enrolment, to write to all who learn one.

Upgrades a database with data: school's events fill the instrument in.
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("enrolments", "bulk_emails"):
        op.add_column(table, sa.Column("instrument", sa.String(), nullable=True))
