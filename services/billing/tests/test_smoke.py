from fastapi.testclient import TestClient
from sqlalchemy import inspect, text

from app.config import Settings
from app.main import build_app
from songthrush_common import testing


def test_starts_healthy_without_nats():
    url = testing.fresh_database("billing_test")
    app = build_app(Settings(database_url=url, nats_url=testing.UNREACHABLE_NATS))
    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ok"}
        assert client.get("/nothing").json()["code"] == "not_found"
        tables = set(inspect(app.state.db.engine).get_table_names())
        assert {"outbox", "inbox", "invoices", "invoice_lines", "payments"} <= tables
        assert {"instruments", "rentals", "teacher_rates", "closed_months", "pay_rows"} <= tables
        with app.state.db.engine.connect() as connection:
            prices = connection.execute(text("SELECT rent, deposit FROM rental_prices")).all()
        assert prices == [(900, 2000)]
