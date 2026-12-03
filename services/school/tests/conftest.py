import uuid
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import Settings
from app.handlers import SUBSCRIPTIONS
from app.main import build_app
from app.models import Course
from songthrush_common import testing
from songthrush_common.db import Database
from songthrush_common.migrations import run_migrations


@pytest.fixture(scope="session")
def migrated():
    """Settings of a migrated database, and the course catalogue the migration put there."""
    url = testing.fresh_database("school_api_test")
    run_migrations(url, "migrations")
    database = Database(url)
    with database.engine.connect() as connection:
        catalogue = [dict(row) for row in connection.execute(select(Course.__table__)).mappings()]
    database.dispose()
    return Settings(database_url=url, nats_url=testing.UNREACHABLE_NATS), catalogue


@pytest.fixture
def db(migrated):
    settings, catalogue = migrated
    database = Database(settings.database_url)
    testing.clean_tables(database)
    # The catalogue is reference data of the migration: put it back.
    with database.engine.begin() as connection:
        connection.execute(Course.__table__.insert(), catalogue)
    yield database
    database.dispose()


@pytest.fixture
def app(migrated, db):
    application = build_app(migrated[0])
    yield application
    application.state.db.dispose()


class School:
    """The API as each role sees it, and shortcuts for setting things up."""

    def __init__(self, app, db) -> None:
        self.app, self.db = app, db
        self.http = TestClient(app)

    def call(self, role: str | None, method: str, path: str, user_id=None, **kwargs):
        headers = testing.headers(role, user_id) if role else dict(testing.CSRF_HEADERS)
        return self.http.request(method, path, headers=headers, **kwargs)

    def get(self, path, role="office", **kwargs):
        return self.call(role, "GET", path, **kwargs)

    def post(self, path, json=None, role="office", **kwargs):
        return self.call(role, "POST", path, json=json, **kwargs)

    def put(self, path, json=None, role="office", **kwargs):
        return self.call(role, "PUT", path, json=json, **kwargs)

    def delete(self, path, role="office", **kwargs):
        return self.call(role, "DELETE", path, **kwargs)

    def year(self, name="2026/27", first=2026) -> dict:
        response = self.post("/years", year_body(name, first))
        assert response.status_code == 201, response.text
        return response.json()

    def building(self, name="Hlavní budova", hours=None) -> dict:
        created = self.post("/buildings", {"name": name})
        assert created.status_code == 201, created.text
        if hours is None:
            hours = [hours_body(day, "13:00", "20:00") for day in range(5)]
        updated = self.put(f"/buildings/{created.json()['id']}", {"name": name, "hours": hours})
        assert updated.status_code == 200, updated.text
        return updated.json()

    def teacher_event(self, account_id=None, version=1, event_id=None, **changes) -> str:
        """Deliver an `identity.account_changed` event."""
        account_id = str(account_id or uuid.uuid4())
        data = {
            "account_id": account_id,
            "email": "petr@school.test",
            "name": "Petr Dvořák",
            "role": "teacher",
            "family_id": None,
            "active": True,
            "version": version,
            **changes,
        }
        message = testing.envelope("identity.account_changed", data, event_id)
        testing.deliver(self.db, SUBSCRIPTIONS, message)
        return account_id

    def courses(self, kind: str) -> list[dict]:
        return [c for c in self.get("/courses").json() if c["kind"] == kind]


def year_body(name="2026/27", first=2026) -> dict:
    return {
        "name": name,
        "terms": [
            {"start": str(date(first, 9, 1)), "end": str(date(first + 1, 1, 31))},
            {"start": str(date(first + 1, 2, 1)), "end": str(date(first + 1, 6, 30))},
        ],
    }


def hours_body(weekday: int, opens: str, closes: str) -> dict:
    return {"weekday": weekday, "opens": opens, "closes": closes}


@pytest.fixture
def school(app, db):
    return School(app, db)


def refused(response, status: int, code: str) -> None:
    assert (response.status_code, response.json()["code"]) == (status, code), response.text
