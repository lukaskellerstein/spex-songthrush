import uuid
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.handlers import SUBSCRIPTIONS
from app.jobs import jobs
from app.main import build_app
from app.models import RentalPrices
from songthrush_common import clock, testing
from songthrush_common.db import Database
from songthrush_common.migrations import run_migrations
from songthrush_common.scheduler import run_job

# Two weeks before the term that starts on 1.9.2026.
NOW = datetime(2026, 8, 18, 10, 0, tzinfo=clock.PRAGUE)
TERM1 = "00000000-0000-0000-0000-0000000000a1"
TERM2 = "00000000-0000-0000-0000-0000000000a2"
_TERMS = {
    TERM1: (1, "2026-09-01", "2027-01-31"),
    TERM2: (2, "2027-02-01", "2027-06-30"),
}
_COURSES = {
    "violin": ("Housle 45 min", "Violin 45 min"),
    "piano": ("Klavír 30 min", "Piano 30 min"),
    "cello": ("Violoncello 60 min", "Cello 60 min"),
    "theory": ("Hudební teorie 1", "Music theory 1"),
    "ensemble": ("Soubor 1", "Ensemble 1"),
}


def uid(number: int) -> str:
    """Readable ids that sort by their number."""
    return str(uuid.UUID(int=number))


@pytest.fixture(scope="session")
def migrated():
    url = testing.fresh_database("billing_api_test")
    run_migrations(url, "migrations")
    return Settings(database_url=url, nats_url=testing.UNREACHABLE_NATS)


@pytest.fixture
def db(migrated):
    database = Database(migrated.database_url)
    testing.clean_tables(database)
    with database.session() as session:  # the row the migration makes
        session.add(RentalPrices(id=1, rent=900, deposit=2000))
    yield database
    database.dispose()


@pytest.fixture
def app(migrated, db):
    application = build_app(migrated)
    yield application
    application.state.db.dispose()


class Office:
    """The API as each role sees it, school's events, and shortcuts."""

    def __init__(self, app, db) -> None:
        self.app, self.db = app, db
        self.http = TestClient(app)
        self.versions: dict[str, int] = {}
        self.enrolments: dict[str, dict] = {}
        self.sent: list[tuple[str, bytes, dict]] = []
        if app.state.card is not None:
            app.state.card.send = self.send_callback

    def send_callback(self, url: str, body: bytes, headers: dict) -> int:
        """The fake provider's callback, delivered to the app itself."""
        self.sent.append((url, body, headers))
        return self.http.post("/card/callback", content=body, headers=headers).status_code

    def call(self, role: str | None, method: str, path: str, family=None, **kwargs):
        headers = testing.headers(role, family_id=family) if role else dict(testing.CSRF_HEADERS)
        headers |= kwargs.pop("headers", {})
        return self.http.request(method, path, headers=headers, **kwargs)

    def get(self, path, role="office", **kwargs):
        return self.call(role, "GET", path, **kwargs)

    def post(self, path, json=None, role="office", **kwargs):
        return self.call(role, "POST", path, json=json, **kwargs)

    def parent(self, family: str, method: str, path: str, **kwargs):
        return self.call("parent", method, path, family, **kwargs)

    # --- school's events ---

    def event(self, event_type: str, data: dict, event_id=None) -> bool:
        return testing.deliver(
            self.db, SUBSCRIPTIONS, testing.envelope(event_type, data, event_id)
        )

    def _version(self, key: str) -> int:
        self.versions[key] = self.versions.get(key, 0) + 1
        return self.versions[key]

    def family(self, number: int = 1, language: str = "cs", **changes) -> str:
        family_id = uid(1000 + number)
        self.event(
            "school.family_changed",
            {
                "family_id": family_id,
                "name": f"Rodina {number}",
                "parent_name": f"Rodič {number}",
                "email": f"family{number}@home.test",
                "phone": "+420 111",
                "language": language,
                "address": f"Ulice {number}, Brno",
                "status": "active",
                "version": self._version(family_id),
                **changes,
            },
        )
        return family_id

    def enrol(
        self,
        family: str,
        child: int,
        course: str = "violin",
        price: int | None = 7800,
        *,
        term: str = TERM1,
        total: int = 19,
        billable: int | None = None,
        **changes,
    ) -> str:
        """Deliver `school.enrolment_changed` of a new enrolment; returns its id."""
        enrolment_id = uid(100_000 + len(self.enrolments))
        number, start, end = _TERMS[term]
        name_cs, name_en = _COURSES[course]
        data = {
            "enrolment_id": enrolment_id,
            "family_id": family,
            "student_id": uid(child),
            "student_name": f"Dítě {child}",
            "term_id": term,
            "term_name": f"2026/27, {number}. pololetí",
            "year_name": "2026/27",
            "term_number": number,
            "term_start": start,
            "term_end": end,
            "course_id": str(uuid.uuid5(uuid.NAMESPACE_OID, course)),
            "course_name": name_cs,
            "course_name_cs": name_cs,
            "course_name_en": name_en,
            "kind": "individual",
            "teacher_id": uid(7),
            "term_price": price,
            "lessons_total": total,
            "lessons_billable": total if billable is None else billable,
            "status": "active",
            **changes,
        }
        self.enrolments[enrolment_id] = data
        self.change(enrolment_id)
        return enrolment_id

    def change(self, enrolment_id: str, **changes) -> None:
        data = self.enrolments[enrolment_id]
        data.update(changes)
        self.event(
            "school.enrolment_changed", {**data, "version": self._version(enrolment_id)}
        )

    def refund(self, family: str, number: int, amount: int, day: str, **changes) -> dict:
        data = {
            "refund_id": uid(200_000 + number),
            "lesson_id": uid(300_000 + number),
            "family_id": family,
            "student_name": "Dítě 1",
            "course_name": "Housle 45 min",
            "course_name_cs": "Housle 45 min",
            "course_name_en": "Violin 45 min",
            "lesson_date": day,
            "amount": amount,
            "term_id": TERM1,
            **changes,
        }
        self.event("school.refund_due", data)
        return data

    def two_children(self, language: str = "cs") -> str:
        """Child 1: violin 7800 and theory 2900; child 2: piano 5400. Invoice: 15 560."""
        family = self.family(1, language)
        self.enrol(family, 1, "violin", 7800)
        self.enrol(family, 1, "theory", 2900)
        self.enrol(family, 2, "piano", 5400)
        return family

    # --- instruments ---

    def instrument(
        self, number: str = "V-01", kind: str = "violin", size: str | None = "3/4", **changes
    ) -> dict:
        body = {"number": number, "kind": kind, "size": size, "condition": "dobrý", **changes}
        return ok(self.post("/instruments", body))

    def try_rent(self, instrument: dict, child: int = 1, term: str = TERM1):
        return self.post(
            f"/instruments/{instrument['id']}/rent", {"student_id": uid(child), "term_id": term}
        )

    def rent(self, instrument: dict, child: int = 1, term: str = TERM1) -> dict:
        return ok(self.try_rent(instrument, child, term))

    def take_back(self, rental: dict, good: bool = True, repair: bool = False, **changes):
        body = {"good": good, "condition": "po vrácení", "repair": repair, **changes}
        return self.post(f"/rentals/{rental['id']}/return", body)

    def rentals(self) -> list[dict]:
        return ok(self.get("/rentals"))

    def stock(self) -> dict:
        return {i["number"]: i for i in ok(self.get("/instruments"))}

    # --- teachers and pay ---

    def teacher(self, number: int, name: str, **changes) -> str:
        """Deliver `identity.account_changed` of a teacher; returns the id."""
        teacher_id = uid(500_000 + number)
        self.event(
            "identity.account_changed",
            {
                "account_id": teacher_id,
                "email": f"teacher{number}@school.test",
                "name": name,
                "role": "teacher",
                "active": True,
                "version": self._version(teacher_id),
                **changes,
            },
        )
        return teacher_id

    def rate(self, teacher: str, since: str, individual: int, group: int, role="director"):
        return self.call(
            role,
            "PUT",
            f"/teachers/{teacher}/rates",
            json={"valid_from": since, "individual": individual, "group": group},
        )

    # --- the office ---

    def preview(self, term: str = TERM1) -> dict:
        return ok(self.get("/invoices/preview", params={"term_id": term}))

    def issue(self, term: str = TERM1) -> list[dict]:
        return ok(self.post("/invoices/issue", {"term_id": term}))["issued"]

    def issued(self, term: str = TERM1) -> dict:
        """Issue and return the document of the one new invoice."""
        new = self.issue(term)
        assert len(new) == 1, new
        return self.invoice(new[0]["id"])

    def invoice(self, invoice_id: str) -> dict:
        return ok(self.get(f"/invoices/{invoice_id}"))

    def upload(self, *rows: str, raw: bytes | None = None):
        if raw is None:
            raw = statement(*rows)
        return self.call(
            "office", "POST", "/bank/files", content=raw, headers={"Content-Type": "text/csv"}
        )

    def rows(self) -> list[dict]:
        return ok(self.get("/bank/rows"))

    def row(self, **wanted) -> dict:
        found = [r for r in self.rows() if all(r[k] == v for k, v in wanted.items())]
        assert len(found) == 1, found
        return found[0]

    def assign(self, row: dict, invoice: dict):
        return self.post(f"/bank/rows/{row['id']}/assign", {"invoice_id": invoice["id"]})

    def undo(self, row: dict):
        return self.post(f"/bank/rows/{row['id']}/undo")

    def pay_by_card(self, family: str, invoice: dict, number: str = "4242 4242 4242 4242"):
        """Start the payment as the parent and submit the fake provider's page."""
        url = ok(self.parent(family, "POST", f"/family/invoices/{invoice['id']}/pay"))["url"]
        return self.submit_card(url, number)

    def submit_card(self, url: str, number: str):
        path = url.removeprefix("/api/billing")
        return self.http.post(path, json={"card_number": number}, headers=testing.CSRF_HEADERS)

    def events(self, event_type: str) -> list[dict]:
        return [e.data for e in testing.published(self.db, event_type)]

    def job(self, name: str = "unpaid") -> None:
        settings = self.app.state.settings
        assert run_job(self.db, next(job for job in jobs(settings) if job.name == name))


def statement(*rows: str) -> bytes:
    header = "date;amount;currency;variable_symbol;account_name;message"
    return "".join(f"{line}\n" for line in (header, *rows)).encode()


def bank(amount, symbol="", currency="CZK", day="2026-09-03", name="Novakova Jana", note="x"):
    return f"{day};{amount};{currency};{symbol};{name};{note}"


def ok(response, status: int = 200):
    assert response.status_code == status, response.text
    return response.json()


def refused(response, status: int, code: str) -> dict:
    assert (response.status_code, response.json()["code"]) == (status, code), response.text
    return response.json()["params"]


def at(day: date | str, clock_time: str = "12:00", days: int = 0) -> None:
    """Move the frozen clock to a Prague wall-clock moment."""
    moment = datetime.fromisoformat(f"{day}T{clock_time}").replace(tzinfo=clock.PRAGUE)
    clock.set_now(moment + timedelta(days=days))


@pytest.fixture
def office(app, db):
    with clock.freeze(NOW):
        yield Office(app, db)
