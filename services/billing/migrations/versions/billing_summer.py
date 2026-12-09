"""billing_summer

Revision ID: billing_summer
Revises: billing_pay
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "billing_summer"
down_revision = "billing_pay"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("fake_card", sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "fake_card",
        sa.Column("refund_fails", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.add_column("fake_card", sa.Column("refunded_key", sa.String(), nullable=True))
    op.create_table(
        "summer_payment",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("booking_id", sa.Uuid(), nullable=False),
        sa.Column("course_id", sa.Uuid(), nullable=False),
        sa.Column("family_id", sa.Uuid(), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("provider_ref", sa.String(), nullable=False),
        sa.Column("state", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.CheckConstraint(
            "state IN ('started', 'succeeded', 'failed', 'cancelled')",
            name=op.f("ck_summer_payment_state"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_summer_payment")),
        sa.UniqueConstraint("provider_ref", name=op.f("uq_summer_payment_provider_ref")),
    )
    for column in ("booking_id", "course_id", "family_id"):
        op.create_index(op.f(f"ix_summer_payment_{column}"), "summer_payment", [column])
    op.create_table(
        "summer_refund",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("payment_id", sa.Uuid(), nullable=False),
        sa.Column("reason", sa.String(), nullable=False),
        sa.Column("requested_by", sa.String(), nullable=False),
        sa.Column("state", sa.String(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("note", sa.String(), nullable=False),
        sa.Column("done_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "reason IN ('given_up', 'course_cancelled', 'no_place', 'office')",
            name=op.f("ck_summer_refund_reason"),
        ),
        sa.CheckConstraint(
            "state IN ('due', 'done', 'failed', 'by_hand')", name=op.f("ck_summer_refund_state")
        ),
        sa.ForeignKeyConstraint(
            ["payment_id"],
            ["summer_payment.id"],
            name=op.f("fk_summer_refund_payment_id_summer_payment"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_summer_refund")),
        sa.UniqueConstraint("payment_id", name=op.f("uq_summer_refund_payment_id")),
    )


def downgrade() -> None:
    op.drop_table("summer_refund")
    op.drop_table("summer_payment")
    for column in ("refunded_key", "refund_fails", "paid_at"):
        op.drop_column("fake_card", column)
