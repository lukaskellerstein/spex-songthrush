"""Migration 0007 upgrades a database with data (audit findings 1, 4, 8 and 10)."""

from alembic import command
from alembic.config import Config
from sqlalchemy import MetaData, create_engine, inspect, select, text

from app.models import Base
from songthrush_common import testing
from songthrush_common.migrations import run_migrations

from .conftest import at, created


def upgrade_to(url: str, revision: str) -> None:
    engine = create_engine(url)
    with engine.connect() as connection:
        config = Config()
        config.set_main_option("script_location", "migrations")
        config.attributes["connection"] = connection
        command.upgrade(config, revision)
        connection.commit()
    engine.dispose()


def copy_rows(source, target_url: str) -> None:
    """The town's rows into a database of the old schema: only what it has columns for."""
    target = create_engine(target_url)
    old = MetaData()
    old.reflect(target)
    with source.connect() as reading, target.begin() as writing:
        writing.execute(text("TRUNCATE courses CASCADE"))
        for table in Base.metadata.sorted_tables:
            if table.name not in old.tables or table.name in ("outbox", "inbox"):
                continue
            columns = old.tables[table.name].columns.keys()
            rows = [dict(row) for row in reading.execute(select(table)).mappings()]
            if table.name == "lessons":
                rows.sort(key=lambda row: row["source_lesson_id"] is not None)
            for row in rows:
                writing.execute(
                    old.tables[table.name].insert().values({k: row[k] for k in columns})
                )
    target.dispose()


def test_finding_8_the_upgrade_releases_excused_make_ups_of_cancelled_lessons(town):
    town.prices()
    who = town.enrol()
    first, second = town.lessons(to="2026-09-15")
    made = []
    for source, day in ((first, "2026-09-16"), (second, "2026-09-17")):
        created(town.cancel(source), 200)
        made.append(created(town.book(who, source["id"], town.makeup_time(day))))
    at("2026-09-17", "17:10")
    for booking, mark in zip(made, ("excused", "attended"), strict=True):
        row = town.lesson(booking["date"])
        created(town.mark(row, mark), 200)

    url = testing.fresh_database("school_upgrade_test")
    upgrade_to(url, "0006")
    copy_rows(town.db.engine, url)
    run_migrations(url, "migrations")

    engine = create_engine(url)
    with engine.connect() as connection:
        released = dict(
            connection.execute(
                text("SELECT date::text, released FROM lessons WHERE origin = 'makeup'")
            ).all()
        )
        assert released == {"2026-09-16": True, "2026-09-17": False}
        columns = {c["name"] for c in inspect(connection).get_columns("enrolments")}
        assert {"billing_weekday", "end_date"} <= columns
        assert connection.scalar(text("SELECT count(*) FROM enrolments")) == 1
        assert {"past_slots", "lesson_clashes"} <= set(inspect(connection).get_table_names())
        index = connection.scalar(
            text("SELECT indexdef FROM pg_indexes WHERE indexname = 'uq_lessons_makeup'")
        )
        assert "released" in index
    engine.dispose()
