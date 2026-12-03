"""Instruments, rentals and their invoice lines; teachers, rates and closed months."""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def _id(name: str = "id") -> sa.Column:
    return sa.Column(name, sa.Uuid(), nullable=False)


def _column(name: str, type_, nullable: bool = False) -> sa.Column:
    return sa.Column(name, type_, nullable=nullable)


def _fk(table: str, column: str, target: str, key: str = "id") -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column], [f"{target}.{key}"], name=f"fk_{table}_{column}_{target}"
    )


def _check(table: str, name: str, condition: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(condition, name=f"ck_{table}_{name}")


_MOMENT = sa.DateTime(timezone=True)


def upgrade() -> None:
    # --- instruments and rentals -------------------------------------------------------------
    op.create_table(
        "instruments",
        _id(),
        _column("number", sa.Text()),
        _column("kind", sa.Text()),
        _column("size", sa.Text(), nullable=True),
        _column("condition", sa.Text()),
        _column("state", sa.Text()),
        sa.PrimaryKeyConstraint("id", name="pk_instruments"),
        sa.UniqueConstraint("number", name="uq_instruments_number"),
        _check("instruments", "kind", "kind in ('violin', 'cello', 'flute', 'guitar')"),
        _check(
            "instruments",
            "size",
            "(kind = 'violin') = (size IS NOT NULL) AND "
            "(size IS NULL OR size in ('1/4', '1/2', '3/4', '4/4'))",
        ),
        _check("instruments", "state", "state in ('available', 'rented', 'repair')"),
    )
    op.create_table(
        "rentals",
        _id(),
        _id("instrument_id"),
        _id("family_id"),
        _id("student_id"),
        _column("student_name", sa.Text()),
        _id("term_id"),
        _column("term_start", sa.Date()),
        _column("term_name_cs", sa.Text()),
        _column("term_name_en", sa.Text()),
        _column("rented_on", sa.Date()),
        _column("returned_on", sa.Date(), nullable=True),
        _column("returned_good", sa.Boolean(), nullable=True),
        _column("return_note", sa.Text(), nullable=True),
        _column("deposit_repaid_on", sa.Date(), nullable=True),
        _column("deposit_repaid_note", sa.Text(), nullable=True),
        _column("created_at", _MOMENT),
        sa.PrimaryKeyConstraint("id", name="pk_rentals"),
        _check("rentals", "returned", "(returned_on IS NULL) = (returned_good IS NULL)"),
        _check("rentals", "returned_on", "returned_on >= rented_on"),
        _check(
            "rentals",
            "deposit_repaid",
            "deposit_repaid_on IS NULL OR returned_good IS TRUE",
        ),
        _fk("rentals", "instrument_id", "instruments"),
    )
    op.create_index("ix_rentals_family_id", "rentals", ["family_id"])
    # One open rental per instrument.
    op.create_index(
        "uq_rentals_open_instrument",
        "rentals",
        ["instrument_id"],
        unique=True,
        postgresql_where=sa.text("returned_on IS NULL"),
    )
    prices = op.create_table(
        "rental_prices",
        _column("id", sa.Integer()),
        _column("rent", sa.Integer()),
        _column("deposit", sa.Integer()),
        sa.PrimaryKeyConstraint("id", name="pk_rental_prices"),
        _check("rental_prices", "single", "id = 1"),
        _check("rental_prices", "amounts", "rent > 0 AND deposit > 0"),
    )
    op.bulk_insert(prices, [{"id": 1, "rent": 900, "deposit": 2000}])

    # --- invoice lines for rentals -----------------------------------------------------------
    op.add_column("invoice_lines", sa.Column("rental_id", sa.Uuid(), nullable=True))
    op.add_column("invoice_lines", sa.Column("rent_term_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_invoice_lines_rental_id_rentals", "invoice_lines", "rentals", ["rental_id"], ["id"]
    )
    op.drop_constraint("ck_invoice_lines_kind", "invoice_lines", type_="check")
    op.create_check_constraint(
        "ck_invoice_lines_kind",
        "invoice_lines",
        "kind in ('course', 'discount', 'money_back', 'rent', 'deposit')",
    )
    op.create_check_constraint(
        "ck_invoice_lines_rental",
        "invoice_lines",
        "(kind in ('rent', 'deposit')) = (rental_id IS NOT NULL) AND "
        "(kind = 'rent') = (rent_term_id IS NOT NULL)",
    )
    # A deposit is billed once; the rent once per rental and term.
    op.create_index(
        "uq_invoice_lines_deposit_rental",
        "invoice_lines",
        ["rental_id"],
        unique=True,
        postgresql_where=sa.text("kind = 'deposit'"),
    )
    op.create_index(
        "uq_invoice_lines_rent_term",
        "invoice_lines",
        ["rental_id", "rent_term_id"],
        unique=True,
        postgresql_where=sa.text("kind = 'rent'"),
    )

    # --- teachers' pay -----------------------------------------------------------------------
    op.create_table(
        "teachers",
        _id(),
        _column("name", sa.Text()),
        _column("active", sa.Boolean()),
        _column("version", sa.Integer()),
        sa.PrimaryKeyConstraint("id", name="pk_teachers"),
    )
    op.create_table(
        "teacher_rates",
        _id("teacher_id"),
        _column("valid_from", sa.Date()),
        _column("individual_rate", sa.Integer()),
        _column("group_rate", sa.Integer()),
        sa.PrimaryKeyConstraint("teacher_id", "valid_from", name="pk_teacher_rates"),
        _check("teacher_rates", "amounts", "individual_rate >= 0 AND group_rate >= 0"),
        _fk("teacher_rates", "teacher_id", "teachers"),
    )
    op.create_table(
        "closed_months",
        _column("month", sa.Text()),
        _column("closed_at", _MOMENT),
        sa.PrimaryKeyConstraint("month", name="pk_closed_months"),
    )
    op.create_table(
        "pay_rows",
        _column("month", sa.Text()),
        _id("teacher_id"),
        _column("teacher_name", sa.Text()),
        _column("individual_minutes", sa.Integer()),
        _column("group_minutes", sa.Integer()),
        _column("pay", sa.Integer()),
        sa.PrimaryKeyConstraint("month", "teacher_id", name="pk_pay_rows"),
        _fk("pay_rows", "month", "closed_months", "month"),
    )
    # INV-3: a closed month's figures stay as they were.
    op.execute(
        """
        CREATE FUNCTION refuse_closed_month_change() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'closed months are never updated or deleted';
        END $$
        """
    )
    for table in ("closed_months", "pay_rows"):
        op.execute(
            f"CREATE TRIGGER {table}_immutable BEFORE UPDATE OR DELETE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION refuse_closed_month_change()"
        )
