import uuid
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import Settings
from app.handlers import SUBSCRIPTIONS
from app.main import build_app
from app.models import Course
from songthrush_common import clock, testing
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


# --- joining -----------------------------------------------------------------------------

# A Thursday before the school year; 1.9.2026 is a Tuesday.
NOW = datetime(2026, 8, 20, 10, 0, tzinfo=clock.PRAGUE)
MONDAY, TUESDAY, WEDNESDAY = 0, 1, 2


class Town(School):
    """A school with two buildings, rooms, teachers and a year, ready for families."""

    def __init__(self, app, db) -> None:
        super().__init__(app, db)
        year = self.year()
        self.term1, self.term2 = year["terms"]
        self.year_id = year["id"]
        added = self.post(
            f"/years/{self.year_id}/breaks",
            {"name": "Podzimní", "start": "2026-10-29", "end": "2026-10-30"},
        )
        assert added.status_code == 201, added.text
        week = [hours_body(day, "13:00", "20:00") for day in range(5)]
        self.main = self.building("Hlavní budova", week)
        self.garden = self.building("Zahradní dům", week)
        self.piano_room = self.room(self.main, "Klavírní", piano=True)
        self.drum_room = self.room(self.main, "Bicí", drum_kit=True)
        self.plain_room = self.room(self.main, "Malá")
        self.hall = self.room(self.main, "Sál", capacity=20, grand_piano=True, hall=True)
        self.garden_room = self.room(self.garden, "Altán", piano=True, capacity=10)
        # Petr teaches piano and violin in both buildings, Jana violin and piano too.
        self.petr = self.teacher("Petr Dvořák", ["piano", "violin"])
        self.jana = self.teacher("Jana Malá", ["piano", "violin"])
        self.songbirds = self.group_course("Zpěváčci", size_limit=2)

    def room(self, building, name, capacity=3, **equipment) -> str:
        made = self.post(
            f"/buildings/{building['id']}/rooms",
            {"name": name, "capacity": capacity, **equipment},
        )
        assert made.status_code == 201, made.text
        return made.json()["id"]

    def teacher(self, name, instruments, availability=None, **event) -> str:
        teacher_id = self.teacher_event(name=name, **event)
        saved = self.put(f"/teachers/{teacher_id}/instruments", {"instruments": instruments})
        assert saved.status_code == 200, saved.text
        if availability is None:
            availability = [
                {"building_id": b["id"], "weekday": day, "from": "13:00", "to": "20:00"}
                for b in (self.main, self.garden)
                for day in range(5)
            ]
        self.available(teacher_id, availability)
        return teacher_id

    def available(self, teacher_id, availability) -> None:
        saved = self.put(f"/teachers/{teacher_id}/availability", {"availability": availability})
        assert saved.status_code == 200, saved.text

    def course(self, instrument="violin", minutes=45) -> str:
        return next(
            c["id"]
            for c in self.courses("individual")
            if c["instrument"] == instrument and c["minutes"] == minutes
        )

    def group_course(self, name_cs, **changes) -> str:
        course = next(c for c in self.courses("group") if c["name_cs"] == name_cs)
        body = {
            k: course[k]
            for k in ("name_cs", "name_en", "minutes", "size_limit", "min_age", "max_age")
        }
        saved = self.put(f"/courses/{course['id']}", {**body, **changes})
        assert saved.status_code == 200, saved.text
        return course["id"]

    def apply(self, address="10.0.0.1", **changes):
        body = {
            "language": "cs",
            "parent_name": "Eva Nováková",
            "email": "eva@home.test",
            "phone": "+420 111 222 333",
            "student_name": "Eliška Nováková",
            "birth_date": "2021-03-05",
            "instrument": "violin",
            "days": [0, 1],
            "times": "po 15. hodině",
            "experience": "",
            "photo_consent": False,
            **changes,
        }
        body = {k: v for k, v in body.items() if v is not None}
        headers = {**testing.CSRF_HEADERS, "X-Real-IP": address}
        # The application time orders the queue: no two at the same frozen moment.
        clock.advance(timedelta(seconds=1))
        return self.http.post("/apply", json=body, headers=headers)

    def applications(self) -> list[dict]:
        return self.get("/applications").json()

    def application(self, application_id) -> dict:
        return next(a for a in self.applications() if a["id"] == application_id)

    def applicant(self, number=1, **changes) -> dict:
        """A new family applying; returns the application as the office sees it."""
        response = self.apply(
            address=f"10.1.{number // 200}.{number % 200}",
            email=f"family{number}@home.test",
            parent_name=f"Rodič {number}",
            student_name=f"Dítě {number}",
            **changes,
        )
        assert response.status_code == 201, response.text
        email = f"family{number}@home.test"
        return [a for a in self.applications() if a["family"]["email"] == email][-1]

    def as_parent(self, family_id, method, path, json=None):
        headers = testing.headers("parent", family_id=family_id)
        return self.http.request(method, path, headers=headers, json=json)

    def trial_body(self, **changes) -> dict:
        return {
            "date": "2026-09-07",  # a Monday
            "start": "15:00",
            "minutes": 45,
            "teacher_id": self.petr,
            "room_id": self.plain_room,
            **changes,
        }

    def trial(self, application, **changes):
        return self.post(f"/applications/{application['id']}/trial", self.trial_body(**changes))

    def offer_body(self, **changes) -> dict:
        return {
            "course_id": self.course(),
            "teacher_id": self.petr,
            "room_id": self.plain_room,
            "weekday": MONDAY,
            "start": "15:00",
            "start_date": "2026-09-07",
            **changes,
        }

    def offer(self, application, **changes):
        return self.post(f"/applications/{application['id']}/offer", self.offer_body(**changes))

    def group_body(self, **changes) -> dict:
        return {
            "course_id": self.songbirds,
            "term_id": self.term1["id"],
            "teacher_id": self.jana,
            "room_id": self.hall,
            "weekday": TUESDAY,
            "start": "16:00",
            **changes,
        }

    def group(self, **changes) -> dict:
        made = self.post("/groups", self.group_body(**changes))
        assert made.status_code == 201, made.text
        return made.json()

    def songbird(self, number, **changes) -> dict:
        return self.applicant(number, instrument=None, course_id=self.songbirds, **changes)

    def group_offer(self, application, group, start_date="2026-09-08"):
        return self.post(
            f"/applications/{application['id']}/offer",
            {"group_id": group["id"], "start_date": start_date},
        )

    def answer(self, application, answer):
        """The parent accepts or declines the application's offer."""
        current = self.application(application["id"])
        return self.as_parent(
            current["family"]["id"], "POST", f"/family/offers/{current['offer']['id']}/{answer}"
        )

    def enrol(self, number=1, **offer) -> dict:
        """A new family with an accepted place (by default Mondays 15:00 with Petr)."""
        application = self.applicant(number)
        created(self.offer(application, **offer))
        created(self.answer(application, "accept"), 200)
        return self.enrolled(application)

    def member(self, number, group, start_date="2026-09-08") -> dict:
        """A new family with an accepted place in a group."""
        application = self.songbird(number)
        created(self.group_offer(application, group, start_date))
        created(self.answer(application, "accept"), 200)
        return self.enrolled(application)

    def enrolled(self, application) -> dict:
        current = self.application(application["id"])
        return {
            "application": current["id"],
            "family": current["family"]["id"],
            "student": current["student"]["id"],
            "enrolment": current["enrolment"]["id"],
        }

    def lessons(self, role="office", user_id=None, **params) -> list[dict]:
        params = {"from": "2026-09-01", "to": "2027-06-30", **params}
        return created(self.get("/lessons", role=role, user_id=user_id, params=params), 200)

    def lesson(self, day, **params) -> dict:
        """The one lesson of a date."""
        found = self.lessons(**{"from": day, "to": day, **params})
        assert len(found) == 1, found
        return found[0]

    def family_lessons(self, family) -> dict:
        return created(self.as_parent(family, "GET", "/family/lessons"), 200)

    def mark(self, lesson, mark="attended", role="office", user_id=None, **extra):
        students = [{"student_id": s["student_id"], "mark": mark, **extra}
                    for s in lesson["students"]]
        return self.call(role, "PUT", f"/lessons/{lesson['id']}/marks", user_id,
                         json={"students": students})

    def cancel(self, lesson, by="teacher", role="office", user_id=None, **extra):
        return self.call(role, "POST", f"/lessons/{lesson['id']}/cancel", user_id,
                         json={"by": by, **extra})

    def excuse(self, who, lesson):
        return self.as_parent(who["family"], "POST", f"/family/lessons/{lesson['id']}/excuse",
                              {"student_id": who["student"]})

    def makeup_time(self, day, start="17:00", minutes=45, **changes) -> dict:
        body = {"date": day, "start": start, "minutes": minutes, "teacher_id": self.petr,
                "room_id": self.plain_room, **changes}
        return created(self.post("/makeup-times", body))

    def book(self, who, lesson_id, offered):
        return self.as_parent(who["family"], "POST", "/family/makeups",
                              {"lesson_id": lesson_id, "makeup_time_id": offered["id"]})

    def prices(self, individual=7810, groups=None) -> None:
        body = {"individual": {"30": individual, "45": individual, "60": individual},
                "groups": groups or {}}
        created(self.put(f"/years/{self.year_id}/prices", body, role="director"), 200)

    def events(self, event_type) -> list[dict]:
        return [e.data for e in testing.published(self.db, event_type)]


def at(day: str, clock_time: str = "12:00"):
    """Move the frozen clock to a Prague wall-clock moment."""
    moment = datetime.fromisoformat(f"{day}T{clock_time}").replace(tzinfo=clock.PRAGUE)
    clock.set_now(moment)


def created(response, status=201) -> dict:
    assert response.status_code == status, response.text
    return response.json()


@pytest.fixture
def town(app, db):
    with clock.freeze(NOW):
        yield Town(app, db)
