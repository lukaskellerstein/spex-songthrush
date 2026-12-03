import pytest
from fastapi.testclient import TestClient

from app.db.models import Base
from app.main import build
from common import testing
from common.config import load_settings


@pytest.fixture(scope="session")
def database():
    return testing.fresh_database("messages", migrations="migrations")


@pytest.fixture
def db(database):
    testing.reset(database, Base.metadata)
    return database


@pytest.fixture
def outbox(tmp_path, monkeypatch):
    monkeypatch.setenv("OUTBOX_DIR", str(tmp_path))
    return tmp_path


@pytest.fixture
def app(db, outbox):
    return build(
        load_settings("messages"), db, start_bus=False, public_key=testing.KEY.public_key()
    )


@pytest.fixture
def client(app):
    with TestClient(app) as test_client:
        yield test_client
