"""Buildings, rooms, school years and courses."""

import sqlalchemy as sa
from alembic import op

revision = "school_0002"
down_revision = "school_0001"


def upgrade() -> None:
    op.create_table(
        "buildings",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(200), nullable=False, unique=True),
        sa.Column("hours", sa.JSON, nullable=False),
    )
    op.create_table(
        "rooms",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("building_id", sa.Integer, sa.ForeignKey("buildings.id"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("piano", sa.Boolean, nullable=False),
        sa.Column("grand_piano", sa.Boolean, nullable=False),
        sa.Column("drum_room", sa.Boolean, nullable=False),
        sa.Column("size", sa.Integer, nullable=False),
        sa.UniqueConstraint("building_id", "name"),
    )
    op.create_table(
        "school_years",
        sa.Column("year", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column("term1_start", sa.Date, nullable=False),
        sa.Column("term1_end", sa.Date, nullable=False),
        sa.Column("term2_start", sa.Date, nullable=False),
        sa.Column("term2_end", sa.Date, nullable=False),
        sa.Column("breaks", sa.JSON, nullable=False),
    )
    op.create_table(
        "instruments",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(200), nullable=False, unique=True),
    )
    op.create_table(
        "group_courses",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(200), nullable=False, unique=True),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("level", sa.Integer),
        sa.Column("min_age", sa.Integer, nullable=False),
        sa.Column("max_age", sa.Integer, nullable=False),
        sa.Column("size_limit", sa.Integer, nullable=False),
        sa.Column("length_minutes", sa.Integer, nullable=False),
    )
