"""Teachers' rates and the closed months."""

import sqlalchemy as sa
from alembic import op

revision = "billing_0006"
down_revision = "billing_0005"


def upgrade() -> None:
    op.create_table(
        "teacher_rates",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("teacher_id", sa.String(36), nullable=False),
        sa.Column("individual", sa.Integer, nullable=False),
        sa.Column("group_rate", sa.Integer, nullable=False),
        sa.Column("set_at", sa.Float(precision=53), nullable=False),
    )
    op.create_table(
        "pay_months",
        sa.Column("year", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column("month", sa.Integer, primary_key=True, autoincrement=False),
    )
    op.create_table(
        "pay_rows",
        sa.Column("year", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column("month", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column("teacher_id", sa.String(36), primary_key=True),
        sa.Column("teacher", sa.String(200), nullable=False),
        sa.Column("individual_minutes", sa.Integer, nullable=False),
        sa.Column("group_minutes", sa.Integer, nullable=False),
        sa.Column("individual_rate", sa.Integer),
        sa.Column("group_rate", sa.Integer),
    )
