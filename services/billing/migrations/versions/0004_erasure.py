"""Erased families, and the one way an invoice may go: after its ten years."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "erased_families",
        sa.Column("family_id", sa.Uuid(), nullable=False),
        sa.Column("erased_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("family_id", name="pk_erased_families"),
    )
    # Still no update ever. A delete only in a transaction that says before which issue
    # date invoices may be purged, and only of an invoice (or its line) issued before it.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION refuse_invoice_change() RETURNS trigger
        LANGUAGE plpgsql AS $$
        DECLARE
            purge_before date := nullif(current_setting('songthrush.purge_before', true), '');
            issued date;
        BEGIN
            IF TG_OP = 'DELETE' AND purge_before IS NOT NULL THEN
                IF TG_TABLE_NAME = 'invoices' THEN
                    issued := OLD.issued_on;
                ELSE
                    SELECT issued_on INTO issued FROM invoices WHERE id = OLD.invoice_id;
                END IF;
                IF issued < purge_before THEN
                    RETURN OLD;
                END IF;
            END IF;
            RAISE EXCEPTION 'invoices are never updated or deleted';
        END $$
        """
    )
