"""Invoices and payments: projections of school, invoices, payments, bank rows, money back."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def _id(name: str = "id") -> sa.Column:
    return sa.Column(name, sa.Uuid(), nullable=False)


def _column(name: str, type_, nullable: bool = False) -> sa.Column:
    return sa.Column(name, type_, nullable=nullable)


def _fk(table: str, column: str, target: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column], [f"{target}.id"], name=f"fk_{table}_{column}_{target}"
    )


def _check(table: str, name: str, condition: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(condition, name=f"ck_{table}_{name}")


_MOMENT = sa.DateTime(timezone=True)
_MONEY = sa.Numeric(12, 2)


def upgrade() -> None:
    # --- projections of school -------------------------------------------------------------
    op.create_table(
        "families",
        _id("family_id"),
        _column("name", sa.Text()),
        _column("parent_name", sa.Text()),
        _column("email", sa.Text()),
        _column("phone", sa.Text()),
        _column("language", sa.Text()),
        _column("address", sa.Text()),
        _column("status", sa.Text()),
        _column("version", sa.Integer()),
        sa.PrimaryKeyConstraint("family_id", name="pk_families"),
    )
    op.create_table(
        "enrolments",
        _id("enrolment_id"),
        _id("family_id"),
        _id("student_id"),
        _column("student_name", sa.Text()),
        _id("term_id"),
        _column("term_name", sa.Text()),
        _column("term_start", sa.Date()),
        _column("term_end", sa.Date()),
        _column("year_name", sa.Text(), nullable=True),
        _column("term_number", sa.Integer(), nullable=True),
        _id("course_id"),
        _column("course_name", sa.Text()),
        _column("course_name_cs", sa.Text(), nullable=True),
        _column("course_name_en", sa.Text(), nullable=True),
        _column("kind", sa.Text()),
        _column("term_price", sa.Integer(), nullable=True),
        _column("lessons_total", sa.Integer()),
        _column("lessons_billable", sa.Integer()),
        _column("status", sa.Text()),
        _column("version", sa.Integer()),
        sa.PrimaryKeyConstraint("enrolment_id", name="pk_enrolments"),
    )
    op.create_index("ix_enrolments_family_id", "enrolments", ["family_id"])
    op.create_index("ix_enrolments_term_id", "enrolments", ["term_id"])

    # --- invoices ----------------------------------------------------------------------------
    op.create_table(
        "invoices",
        _id(),
        _column("year", sa.Integer()),
        _column("seq", sa.Integer()),
        _column("number", sa.Text()),
        _column("variable_symbol", sa.Text()),
        _id("family_id"),
        _id("term_id"),
        _column("issued_on", sa.Date()),
        _column("due_on", sa.Date()),
        _column("total", sa.Integer()),
        _column("family_name", sa.Text()),
        _column("parent_name", sa.Text()),
        _column("address", sa.Text()),
        _column("term_name_cs", sa.Text()),
        _column("term_name_en", sa.Text()),
        _column("account_name", sa.Text()),
        _column("account_number", sa.Text()),
        _column("created_at", _MOMENT),
        sa.PrimaryKeyConstraint("id", name="pk_invoices"),
        sa.UniqueConstraint("year", "seq", name="uq_invoices_year"),
        sa.UniqueConstraint("number", name="uq_invoices_number"),
        sa.UniqueConstraint("variable_symbol", name="uq_invoices_variable_symbol"),
        _check("invoices", "total", "total >= 0"),
        _check("invoices", "seq", "seq >= 1"),
    )
    op.create_index("ix_invoices_family_id", "invoices", ["family_id"])
    op.create_table(
        "invoice_lines",
        _id(),
        _id("invoice_id"),
        _column("position", sa.Integer()),
        _column("kind", sa.Text()),
        _column("student_id", sa.Uuid(), nullable=True),
        _column("student_name", sa.Text()),
        _column("enrolment_id", sa.Uuid(), nullable=True),
        _column("course_name_cs", sa.Text()),
        _column("course_name_en", sa.Text()),
        _column("lesson_date", sa.Date(), nullable=True),
        _column("term_price", sa.Integer(), nullable=True),
        _column("lessons_total", sa.Integer(), nullable=True),
        _column("lessons_billable", sa.Integer(), nullable=True),
        _column("amount", sa.Integer()),
        sa.PrimaryKeyConstraint("id", name="pk_invoice_lines"),
        sa.UniqueConstraint("invoice_id", "position", name="uq_invoice_lines_invoice_id"),
        _check("invoice_lines", "kind", "kind in ('course', 'discount', 'money_back')"),
        _fk("invoice_lines", "invoice_id", "invoices"),
    )
    # An enrolment is charged once, ever.
    op.create_index(
        "uq_invoice_lines_course_enrolment",
        "invoice_lines",
        ["enrolment_id"],
        unique=True,
        postgresql_where=sa.text("kind = 'course'"),
    )
    # INV-2: whatever the code does, an issued invoice stays as it was.
    op.execute(
        """
        CREATE FUNCTION refuse_invoice_change() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'invoices are never updated or deleted';
        END $$
        """
    )
    for table in ("invoices", "invoice_lines"):
        op.execute(
            f"CREATE TRIGGER {table}_immutable BEFORE UPDATE OR DELETE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION refuse_invoice_change()"
        )

    # --- payments ----------------------------------------------------------------------------
    op.create_table(
        "card_payments",
        _id(),
        _id("invoice_id"),
        _column("amount", _MONEY),
        _column("status", sa.Text()),
        _column("created_at", _MOMENT),
        sa.PrimaryKeyConstraint("id", name="pk_card_payments"),
        _check("card_payments", "status", "status in ('pending', 'declined', 'succeeded')"),
        _check("card_payments", "amount", "amount > 0"),
        _fk("card_payments", "invoice_id", "invoices"),
    )
    op.create_index("ix_card_payments_invoice_id", "card_payments", ["invoice_id"])
    op.create_table(
        "bank_rows",
        _id(),
        sa.Column("seq", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        _column("identity", sa.Text()),
        _column("date", sa.Date()),
        _column("amount", _MONEY),
        _column("currency", sa.Text()),
        _column("variable_symbol", sa.Text()),
        _column("account_name", sa.Text()),
        _column("message", sa.Text()),
        _column("state", sa.Text()),
        _column("note", sa.Text(), nullable=True),
        _column("uploaded_at", _MOMENT),
        sa.PrimaryKeyConstraint("id", name="pk_bank_rows"),
        sa.UniqueConstraint("identity", name="uq_bank_rows_identity"),
        _check("bank_rows", "state", "state in ('unmatched', 'matched', 'assigned', 'aside')"),
    )
    op.create_table(
        "payments",
        _id(),
        _id("invoice_id"),
        _column("source", sa.Text()),
        _column("bank_row_id", sa.Uuid(), nullable=True),
        _column("card_payment_id", sa.Uuid(), nullable=True),
        _column("amount", _MONEY),
        _column("created_at", _MOMENT),
        _column("undone_at", _MOMENT, nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_payments"),
        _check(
            "payments",
            "source",
            "(source = 'bank' AND bank_row_id IS NOT NULL AND card_payment_id IS NULL) OR "
            "(source = 'card' AND card_payment_id IS NOT NULL AND bank_row_id IS NULL)",
        ),
        _check("payments", "amount", "amount > 0"),
        sa.UniqueConstraint("card_payment_id", name="uq_payments_card_payment_id"),
        _fk("payments", "invoice_id", "invoices"),
        _fk("payments", "bank_row_id", "bank_rows"),
        _fk("payments", "card_payment_id", "card_payments"),
    )
    op.create_index("ix_payments_invoice_id", "payments", ["invoice_id"])
    op.create_index(
        "uq_payments_bank_row_id",
        "payments",
        ["bank_row_id"],
        unique=True,
        postgresql_where=sa.text("undone_at IS NULL"),
    )

    # --- money back, reminders, blocks -----------------------------------------------------
    op.create_table(
        "credits",
        _id(),
        _id("lesson_id"),
        _id("family_id"),
        _column("student_name", sa.Text()),
        _column("course_name_cs", sa.Text()),
        _column("course_name_en", sa.Text()),
        _column("lesson_date", sa.Date()),
        _column("amount", sa.Integer()),
        _id("term_id"),
        _column("received_at", _MOMENT),
        sa.PrimaryKeyConstraint("id", name="pk_credits"),
        sa.UniqueConstraint("lesson_id", name="uq_credits_lesson_id"),
        _check("credits", "amount", "amount >= 0"),
    )
    op.create_index("ix_credits_family_id", "credits", ["family_id"])
    op.create_table(
        "credit_uses",
        _id(),
        _id("credit_id"),
        # Null when the office repaid the money by transfer.
        _column("invoice_id", sa.Uuid(), nullable=True),
        _column("amount", sa.Integer()),
        _column("note", sa.Text(), nullable=True),
        _column("used_on", sa.Date()),
        sa.PrimaryKeyConstraint("id", name="pk_credit_uses"),
        _check("credit_uses", "amount", "amount > 0"),
        _fk("credit_uses", "credit_id", "credits"),
        _fk("credit_uses", "invoice_id", "invoices"),
    )
    op.create_index("ix_credit_uses_credit_id", "credit_uses", ["credit_id"])
    op.create_table(
        "reminders",
        _id("invoice_id"),
        _column("sent_on", sa.Date()),
        sa.PrimaryKeyConstraint("invoice_id", name="pk_reminders"),
        _fk("reminders", "invoice_id", "invoices"),
    )
    op.create_table(
        "family_blocks",
        _id("family_id"),
        _column("blocked", sa.Boolean()),
        _column("version", sa.Integer()),
        sa.PrimaryKeyConstraint("family_id", name="pk_family_blocks"),
    )
