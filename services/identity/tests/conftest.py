import uuid

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.handlers import SUBSCRIPTIONS
from app.main import build_app
from songthrush_common import clock, testing
from songthrush_common.db import Database
from songthrush_common.migrations import run_migrations

PASSWORD = "correct horse battery"


@pytest.fixture(scope="session")
def settings():
    url = testing.fresh_database("identity_test")
    run_migrations(url, "migrations")
    return Settings(
        database_url=url, nats_url=testing.UNREACHABLE_NATS, public_url="http://school.test"
    )


@pytest.fixture
def db(settings):
    database = Database(settings.database_url)
    testing.clean_tables(database)
    yield database
    database.dispose()
    clock.reset()


class Browser:
    """One browser talking through the gateway: cookies, CSRF header, auth_request."""

    def __init__(self, app, address: str = "10.0.0.1") -> None:
        self.http = TestClient(app)
        self.address = address

    def token(self) -> str:
        response = self.http.get("/internal/auth")
        assert response.status_code == 200
        return response.headers["X-Internal-Token"]

    def request(self, method: str, path: str, **kwargs):
        headers = {**testing.CSRF_HEADERS, "X-Real-IP": self.address}
        if token := self.token():
            headers["X-Internal-Token"] = token
        headers.update(kwargs.pop("headers", {}))
        return self.http.request(method, path, headers=headers, **kwargs)

    def get(self, path, **kwargs):
        return self.request("GET", path, **kwargs)

    def post(self, path, **kwargs):
        return self.request("POST", path, **kwargs)

    def sign_in(self, email: str, password: str = PASSWORD):
        return self.post("/signin/password", json={"email": email, "password": password})

    def signed_in(self) -> bool:
        return self.token() != ""


@pytest.fixture
def app(settings, db):
    application = build_app(settings)
    yield application
    application.state.db.dispose()


@pytest.fixture
def browser(app):
    return lambda address="10.0.0.1": Browser(app, address)


class World:
    def __init__(self, settings, db, browser) -> None:
        self.settings, self.db, self.browser = settings, db, browser

    def cli(self, *argv: str) -> int:
        from app.cli import main

        return main(list(argv), self.settings)

    def director(self) -> Browser:
        assert (
            self.cli("create-director", "--email", "boss@school.test", "--password", PASSWORD) == 0
        )
        client = self.browser()
        assert client.sign_in("boss@school.test").status_code == 200
        return client

    def create(self, by: Browser, email: str, role: str, password: str = PASSWORD):
        return by.post(
            "/accounts", json={"email": email, "name": email, "role": role, "password": password}
        )

    def staff(self, by: Browser, role: str, email: str | None = None) -> tuple[Browser, str]:
        """Create an account and sign it in; returns the browser and the account id."""
        email = email or f"{role}@school.test"
        response = self.create(by, email, role)
        assert response.status_code == 201, response.text
        client = self.browser()
        assert client.sign_in(email).status_code == 200
        return client, response.json()["id"]

    def family(self, version=1, family_id=None, event_id=None, **changes) -> uuid.UUID:
        """Deliver a `school.family_changed` event."""
        family_id = family_id or uuid.uuid4()
        data = {
            "family_id": str(family_id),
            "name": "Nováková",
            "parent_name": "Jana Nováková",
            "email": "jana@home.test",
            "phone": "+420 600 000 000",
            "language": "cs",
            "address": "Brno",
            "status": "active",
            "version": version,
            **changes,
        }
        message = testing.envelope("school.family_changed", data, event_id)
        testing.deliver(self.db, SUBSCRIPTIONS, message)
        return family_id

    def links(self) -> list[dict]:
        return [e.data for e in testing.published(self.db, "identity.signin_link_requested")]

    def request_link(self, email: str, address: str = "10.0.0.9"):
        return self.browser(address).post("/signin/link-request", json={"email": email})

    def link_token(self, email: str = "jana@home.test") -> str:
        assert self.request_link(email).status_code == 202
        return self.links()[-1]["url"].split("#token=")[1]

    def use_link(self, token: str, client: Browser | None = None):
        client = client or self.browser()
        return client, client.post("/signin/link", json={"token": token})


@pytest.fixture
def world(settings, db, browser):
    return World(settings, db, browser)
