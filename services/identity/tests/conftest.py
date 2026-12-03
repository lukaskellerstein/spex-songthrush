import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient

from app.db.models import Base
from app.main import build
from common import testing
from common.config import load_settings


@pytest.fixture(scope="session")
def database():
    return testing.fresh_database("identity", migrations="migrations")


@pytest.fixture
def db(database):
    testing.reset(database, Base.metadata)
    return database


@pytest.fixture
def key() -> Ed25519PrivateKey:
    return testing.KEY


@pytest.fixture
def client(db):
    app = build(
        load_settings("identity"),
        db,
        start_bus=False,
        public_key=testing.KEY.public_key(),
        private_key=testing.KEY,
    )
    with TestClient(app, headers={"X-Requested-With": "test"}) as test_client:
        yield test_client
