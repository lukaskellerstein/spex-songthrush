import os

import pytest

from songthrush_common import clock, testing
from songthrush_common.config import Settings
from songthrush_common.db import Database
from songthrush_common.migrations import run_migrations

MIGRATIONS = os.path.join(os.path.dirname(__file__), "migrations")


@pytest.fixture(scope="session")
def database_url():
    url = testing.fresh_database("common_test")
    run_migrations(url, MIGRATIONS)
    run_migrations(url, MIGRATIONS)  # a second start changes nothing
    return url


@pytest.fixture
def db(database_url):
    database = Database(database_url)
    testing.clean_tables(database)
    yield database
    database.dispose()


@pytest.fixture
def settings(database_url):
    return Settings(
        service_name="common",
        database_url=database_url,
        nats_url=testing.UNREACHABLE_NATS,
        migrations_dir=MIGRATIONS,
    )


@pytest.fixture(autouse=True)
def real_clock():
    yield
    clock.reset()
