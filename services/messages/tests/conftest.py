import pytest

from app.config import Settings
from songthrush_common import testing
from songthrush_common.db import Database
from songthrush_common.migrations import run_migrations


@pytest.fixture(scope="session")
def database_url():
    url = testing.fresh_database("messages_test")
    run_migrations(url, "migrations")
    return url


@pytest.fixture
def db(database_url):
    database = Database(database_url)
    testing.clean_tables(database)
    yield database
    database.dispose()


@pytest.fixture
def settings(database_url, tmp_path):
    return Settings(
        database_url=database_url,
        nats_url=testing.UNREACHABLE_NATS,
        outbox_dir=str(tmp_path / "outbox"),
    )
