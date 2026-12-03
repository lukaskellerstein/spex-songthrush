"""Payments and what they pay, card checkouts, money back paid by bank."""

import sqlalchemy as sa
from alembic import op

revision = "billing_0004"
down_revision = "billing_0003"


def upgrade() -> None:
    op.add_column("invoices", sa.Column("paid_on", sa.Date, nullable=True))
    op.add_column("invoices", sa.Column("reminded_on", sa.Date, nullable=True))
    op.add_column("payers", sa.Column("debt_told", sa.Date, nullable=True))
    op.create_table(
        "payments",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("source", sa.String(8), nullable=False),
        sa.Column("fingerprint", sa.String(80), nullable=False, unique=True),
        sa.Column("date", sa.Date, nullable=False),
        sa.Column("hellers", sa.BigInteger, nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("variable_symbol", sa.String(20), nullable=False),
        sa.Column("account_name", sa.String(200), nullable=False),
        sa.Column("message", sa.String(500), nullable=False),
        sa.Column("state", sa.String(10), nullable=False),
    )
    op.create_table(
        "payment_allocations",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("payment_id", sa.Integer, sa.ForeignKey("payments.id"), nullable=False),
        sa.Column(
            "invoice_id", sa.Integer, sa.ForeignKey("invoices.id"), nullable=False, index=True
        ),
        sa.Column("hellers", sa.BigInteger, nullable=False),
    )
    op.create_table(
        "card_checkouts",
        sa.Column("reference", sa.String(36), primary_key=True),
        sa.Column("invoice_id", sa.Integer, sa.ForeignKey("invoices.id"), nullable=False),
        sa.Column("account_id", sa.String(36), nullable=False),
        sa.Column("hellers", sa.BigInteger, nullable=False),
        sa.Column("result", sa.String(8), nullable=True),
    )
    op.create_table(
        "money_back_paid",
        sa.Column("family_id", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column("lesson_id", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column("student_id", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column("amount", sa.Integer, nullable=False),
        sa.Column("paid_on", sa.Date, nullable=False),
    )
