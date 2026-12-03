"""Migration 0005 upgrades a database with data: issued invoices stay as they were."""

from alembic import command
from alembic.config import Config
from sqlalchemy import MetaData, create_engine, select, text

from app.models import Base
from songthrush_common import testing
from songthrush_common.migrations import run_migrations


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
    """The office's rows into a database of the old schema: only what it has columns for."""
    target = create_engine(target_url)
    old = MetaData()
    old.reflect(target)
    with source.connect() as reading, target.begin() as writing:
        writing.execute(text("TRUNCATE rental_prices"))
        for table in Base.metadata.sorted_tables:
            if table.name not in old.tables or table.name in ("outbox", "inbox"):
                continue
            columns = old.tables[table.name].columns.keys()
            for row in reading.execute(select(table)).mappings():
                writing.execute(
                    old.tables[table.name].insert().values({k: row[k] for k in columns})
                )
    target.dispose()


def test_finding_s1_the_upgrade_keeps_issued_invoices(office):
    family = office.family(1)
    office.enrol(family, 1, "violin", 7800)
    assert office.issued()["total"] == 7800

    url = testing.fresh_database("billing_upgrade_test")
    upgrade_to(url, "0004")
    copy_rows(office.db.engine, url)
    run_migrations(url, "migrations")

    engine = create_engine(url)
    with engine.connect() as connection:
        invoices = connection.execute(
            text("SELECT total, school_address, school_company_id FROM invoices")
        ).all()
        assert [tuple(row) for row in invoices] == [(7800, "", "")]
        assert connection.scalar(text("SELECT count(*) FROM enrolments WHERE end_date IS NULL")) == 1
        assert connection.scalar(text("SELECT count(*) FROM terms")) == 0
        assert connection.scalar(text("SELECT count(*) FROM money_hold")) == 0
    engine.dispose()
