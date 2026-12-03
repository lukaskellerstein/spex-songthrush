"""Audit batch B: end dates of enrolments, terms as school says them, the school's
address and company number on invoices, and the hold on reminders after a restore.

Upgrades a database with data: issued invoices get empty school details; enrolments
and terms are filled by school's events.
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("enrolments", sa.Column("end_date", sa.Date(), nullable=True))
    # Adding a column with a default updates no row: the invoice trigger stays out of it.
    for column in ("school_address", "school_company_id"):
        op.add_column("invoices", sa.Column(column, sa.String(), nullable=False, server_default=""))
    op.create_table(
        "terms",
        sa.Column("term_id", sa.Uuid(), nullable=False),
        sa.Column("year_name", sa.String(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("ends_on", sa.Date(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("term_id", name="pk_terms"),
    )
    op.create_table(
        "money_hold",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("since", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("id = 1", name="ck_money_hold_one"),
        sa.PrimaryKeyConstraint("id", name="pk_money_hold"),
    )
