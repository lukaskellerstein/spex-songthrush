from fastapi.testclient import TestClient
from sqlalchemy import inspect

from app.config import Settings
from app.main import build_app
from songthrush_common import testing


def test_skeleton_starts_healthy_without_nats():
    url = testing.fresh_database("billing_test")
    app = build_app(Settings(database_url=url, nats_url=testing.UNREACHABLE_NATS))
    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ok"}
        assert client.get("/nothing").json()["code"] == "not_found"
        assert {"outbox", "inbox"} <= set(inspect(app.state.db.engine).get_table_names())
