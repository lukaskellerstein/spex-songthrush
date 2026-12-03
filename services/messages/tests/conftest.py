import email
import uuid
from datetime import datetime
from email import policy
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.config import Settings
from app.email import make_sender
from app.handlers import subscriptions
from app.jobs import jobs
from app.main import build_app
from app.models import Message
from app.sms import make_sms_sender
from songthrush_common import clock, testing
from songthrush_common.db import Database
from songthrush_common.migrations import run_migrations
from songthrush_common.scheduler import run_job

NOW = datetime(2026, 12, 3, 10, 0, tzinfo=clock.PRAGUE)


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


def send(db, settings) -> None:
    """One run of the `send` job."""
    [job] = jobs(make_sender(settings), make_sms_sender(settings))
    assert run_job(db, job)


def uid(number: int) -> str:
    """Readable ids that sort by their number."""
    return str(uuid.UUID(int=number))


class World:
    """The service as events and people see it. The app runs without its background threads,
    so nothing is delivered until a test says so."""

    def __init__(self, db, settings) -> None:
        self.db, self.settings = db, settings
        self.app = build_app(settings)
        self.http = TestClient(self.app)
        self.handlers = subscriptions(
            settings.public_url, make_sender(settings), make_sms_sender(settings)
        )
        self.versions: dict[str, int] = {}

    # --- events ---------------------------------------------------------------------------

    def event(self, event_type: str, data: dict, event_id=None):
        message = testing.envelope(event_type, data, event_id)
        testing.deliver(self.db, self.handlers, message)
        return message

    def redeliver(self, message) -> bool:
        return testing.deliver(self.db, self.handlers, message)

    def forget_inbox(self) -> None:
        with self.db.engine.begin() as connection:
            connection.execute(text("DELETE FROM inbox"))

    def _version(self, key: str) -> int:
        self.versions[key] = self.versions.get(key, 0) + 1
        return self.versions[key]

    def family(self, number: int = 1, **changes) -> str:
        family_id = uid(number)
        self.event(
            "school.family_changed",
            {
                "family_id": family_id,
                "name": f"Rodina {number}",
                "parent_name": f"Rodič {number}",
                "email": f"rodic{number}@home.test",
                "phone": f"+420 600 000 00{number}",
                "language": "cs",
                "address": "",
                "status": "active",
                "version": self._version(family_id),
                **changes,
            },
        )
        return family_id

    def enrolment(self, number: int, family: str, **changes) -> str:
        enrolment_id = uid(1000 + number)
        self.event(
            "school.enrolment_changed",
            {
                "enrolment_id": enrolment_id,
                "family_id": family,
                "teacher_id": uid(501),
                "course_id": uid(601),
                "course_name": "Housle 45 min",
                "course_name_cs": "Housle 45 min",
                "term_end": "2027-01-31",
                "status": "active",
                "version": self._version(enrolment_id),
                **changes,
            },
        )
        return enrolment_id

    def teacher(self, number: int, name: str, **changes) -> str:
        account_id = uid(number)
        self.event(
            "identity.account_changed",
            {
                "account_id": account_id,
                "email": f"t{number}@school.test",
                "name": name,
                "role": "teacher",
                "family_id": None,
                "active": True,
                "version": self._version(account_id),
                **changes,
            },
        )
        return account_id

    # --- delivery and the outbox ----------------------------------------------------------

    def send(self) -> None:
        send(self.db, self.settings)

    def messages(self) -> list[Message]:
        with self.db.session() as session:
            return list(
                session.scalars(
                    select(Message).order_by(Message.channel, Message.to_address, Message.id)
                )
            )

    def files(self, channel: str = "email") -> list[Path]:
        return sorted((Path(self.settings.outbox_dir) / channel).glob("[!.]*"))

    def emails(self) -> list:
        """The delivered emails, parsed, by recipient."""
        read = policy.default.clone(utf8=True)
        parsed = [
            email.message_from_bytes(path.read_bytes(), policy=read) for path in self.files()
        ]
        return sorted(parsed, key=lambda m: (str(m["To"]), str(m["Subject"])))

    def texts(self) -> list[str]:
        return [path.read_text(encoding="utf-8") for path in self.files("sms")]

    # --- the API --------------------------------------------------------------------------

    def office(self, method: str, path: str, **kwargs):
        return self.http.request(method, path, headers=testing.headers("office"), **kwargs)

    def export(self, family: str) -> dict:
        path = f"/internal/families/{family}/export"
        return ok(self.http.get(path, headers=testing.headers("service")))

    def parent(self, family: str | None, method: str, path: str, **kwargs):
        headers = testing.headers("parent", family_id=family)
        return self.http.request(method, path, headers=headers, **kwargs)


@pytest.fixture
def world(db, settings):
    with clock.freeze(NOW):
        made = World(db, settings)
        yield made
        made.app.state.db.dispose()


def ok(response):
    assert response.status_code == 200, response.text
    return response.json()


def refused(response, status: int, code: str):
    assert (response.status_code, response.json().get("code")) == (status, code), response.text
