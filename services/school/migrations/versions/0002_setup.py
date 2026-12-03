"""School setup: years, buildings and rooms, the course catalogue, prices, teachers."""

import uuid

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

# Reference data, not sample data. Course ids are the same in every installation.
_COURSE_IDS = uuid.UUID("6f3b8f0e-5f0a-4c7e-9a53-1d2b7c9e4a10")
_INSTRUMENTS = (
    ("piano", "Klavír", "Piano"),
    ("violin", "Housle", "Violin"),
    ("cello", "Violoncello", "Cello"),
    ("guitar", "Kytara", "Guitar"),
    ("flute", "Flétna", "Flute"),
    ("drums", "Bicí", "Drums"),
    ("singing", "Zpěv", "Singing"),
)
# key, Czech name, English name, minutes, youngest, oldest
_GROUPS = (
    ("theory-1", "Hudební teorie 1", "Music theory 1", 45, None, None),
    ("theory-2", "Hudební teorie 2", "Music theory 2", 45, None, None),
    ("theory-3", "Hudební teorie 3", "Music theory 3", 45, None, None),
    ("theory-4", "Hudební teorie 4", "Music theory 4", 45, None, None),
    ("songbirds", "Zpěváčci", "Little Songbirds", 45, 4, 6),
    ("ensemble-1", "Soubor 1", "Ensemble 1", 60, None, None),
    ("ensemble-2", "Soubor 2", "Ensemble 2", 60, None, None),
)


def _id() -> sa.Column:
    return sa.Column("id", sa.Uuid(), nullable=False)


def _column(name: str, type_, nullable: bool = False) -> sa.Column:
    return sa.Column(name, type_, nullable=nullable)


def _fk(table: str, column: str, target: str, cascade: bool = False) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column],
        [f"{target}.id"],
        ondelete="CASCADE" if cascade else None,
        name=f"fk_{table}_{column}_{target}",
    )


def upgrade() -> None:
    op.create_table(
        "school_years",
        _id(),
        _column("name", sa.String()),
        sa.PrimaryKeyConstraint("id", name="pk_school_years"),
        sa.UniqueConstraint("name", name="uq_school_years_name"),
    )
    op.create_table(
        "terms",
        _id(),
        _column("year_id", sa.Uuid()),
        _column("number", sa.Integer()),
        _column("starts_on", sa.Date()),
        _column("ends_on", sa.Date()),
        sa.PrimaryKeyConstraint("id", name="pk_terms"),
        sa.UniqueConstraint("year_id", "number", name="uq_terms_year_id"),
        sa.CheckConstraint("number in (1, 2)", name="ck_terms_number"),
        sa.CheckConstraint("starts_on <= ends_on", name="ck_terms_dates"),
        _fk("terms", "year_id", "school_years", cascade=True),
    )
    op.create_table(
        "breaks",
        _id(),
        _column("year_id", sa.Uuid()),
        _column("name", sa.String()),
        _column("starts_on", sa.Date()),
        _column("ends_on", sa.Date()),
        sa.PrimaryKeyConstraint("id", name="pk_breaks"),
        sa.CheckConstraint("starts_on <= ends_on", name="ck_breaks_dates"),
        _fk("breaks", "year_id", "school_years", cascade=True),
    )
    op.create_index("ix_breaks_year_id", "breaks", ["year_id"])
    op.create_table(
        "buildings",
        _id(),
        _column("name", sa.String()),
        sa.PrimaryKeyConstraint("id", name="pk_buildings"),
        sa.UniqueConstraint("name", name="uq_buildings_name"),
    )
    op.create_table(
        "opening_hours",
        _column("building_id", sa.Uuid()),
        _column("weekday", sa.Integer()),
        _column("opens", sa.Time()),
        _column("closes", sa.Time()),
        sa.PrimaryKeyConstraint("building_id", "weekday", name="pk_opening_hours"),
        sa.CheckConstraint("weekday between 0 and 6", name="ck_opening_hours_weekday"),
        sa.CheckConstraint("opens < closes", name="ck_opening_hours_times"),
        _fk("opening_hours", "building_id", "buildings", cascade=True),
    )
    op.create_table(
        "rooms",
        _id(),
        _column("building_id", sa.Uuid()),
        _column("name", sa.String()),
        _column("capacity", sa.Integer()),
        _column("piano", sa.Boolean()),
        _column("grand_piano", sa.Boolean()),
        _column("drum_kit", sa.Boolean()),
        _column("hall", sa.Boolean()),
        sa.PrimaryKeyConstraint("id", name="pk_rooms"),
        sa.UniqueConstraint("building_id", "name", name="uq_rooms_building_id"),
        sa.CheckConstraint("capacity >= 1", name="ck_rooms_capacity"),
        _fk("rooms", "building_id", "buildings"),
    )
    courses = op.create_table(
        "courses",
        _id(),
        _column("position", sa.Integer()),
        _column("kind", sa.String()),
        _column("instrument", sa.String(), nullable=True),
        _column("minutes", sa.Integer()),
        _column("name_cs", sa.String()),
        _column("name_en", sa.String()),
        _column("size_limit", sa.Integer(), nullable=True),
        _column("min_age", sa.Integer(), nullable=True),
        _column("max_age", sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_courses"),
        sa.UniqueConstraint("position", name="uq_courses_position"),
        sa.UniqueConstraint("instrument", "minutes", name="uq_courses_instrument"),
        sa.CheckConstraint("kind in ('individual', 'group')", name="ck_courses_kind"),
        sa.CheckConstraint(
            "(kind = 'individual') = (instrument is not null)", name="ck_courses_instrument"
        ),
        sa.CheckConstraint("minutes >= 1", name="ck_courses_minutes"),
        sa.CheckConstraint("size_limit >= 1", name="ck_courses_size_limit"),
        sa.CheckConstraint("min_age <= max_age", name="ck_courses_ages"),
    )
    op.create_table(
        "prices",
        _column("year_id", sa.Uuid()),
        _column("course_id", sa.Uuid()),
        _column("amount", sa.Integer()),
        sa.PrimaryKeyConstraint("year_id", "course_id", name="pk_prices"),
        sa.CheckConstraint("amount > 0", name="ck_prices_amount"),
        _fk("prices", "year_id", "school_years", cascade=True),
        _fk("prices", "course_id", "courses"),
    )
    op.create_table(
        "teachers",
        _id(),
        _column("name", sa.String()),
        _column("email", sa.String()),
        _column("active", sa.Boolean()),
        _column("version", sa.Integer()),
        _column("instruments", postgresql.ARRAY(sa.Text())),
        sa.PrimaryKeyConstraint("id", name="pk_teachers"),
    )
    op.create_table(
        "availability",
        _id(),
        _column("teacher_id", sa.Uuid()),
        _column("building_id", sa.Uuid()),
        _column("weekday", sa.Integer()),
        _column("starts_at", sa.Time()),
        _column("ends_at", sa.Time()),
        sa.PrimaryKeyConstraint("id", name="pk_availability"),
        sa.CheckConstraint("weekday between 0 and 6", name="ck_availability_weekday"),
        sa.CheckConstraint("starts_at < ends_at", name="ck_availability_times"),
        _fk("availability", "teacher_id", "teachers", cascade=True),
        _fk("availability", "building_id", "buildings"),
    )
    op.create_index("ix_availability_teacher_id", "availability", ["teacher_id"])

    individual = [
        (f"{code}-{minutes}", "individual", code, minutes, f"{cs} {minutes} min",
         f"{en} {minutes} min", None, None)
        for code, cs, en in _INSTRUMENTS
        for minutes in (30, 45, 60)
    ]
    groups = [
        (key, "group", None, minutes, cs, en, min_age, max_age)
        for key, cs, en, minutes, min_age, max_age in _GROUPS
    ]
    op.bulk_insert(
        courses,
        [
            {
                "id": uuid.uuid5(_COURSE_IDS, key),
                "position": position,
                "kind": kind,
                "instrument": instrument,
                "minutes": minutes,
                "name_cs": name_cs,
                "name_en": name_en,
                "size_limit": None,
                "min_age": min_age,
                "max_age": max_age,
            }
            for position, (
                key, kind, instrument, minutes, name_cs, name_en, min_age, max_age
            ) in enumerate(individual + groups)
        ],
    )
