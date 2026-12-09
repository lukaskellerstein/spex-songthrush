"""A summer course in a hall for 20, and families who book it."""

import uuid
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace

from app.db.models import SummerBooking, SummerCourse, shared
from app.domain import summer as rules
from app.events import summer as events
from common import auth, clock, testing
from tests.school import School, monday

# Ten years old when the course starts.
TEN = date(monday(8).year - 10, 1, 1)


def at(monkeypatch, instant: datetime) -> None:
    """Moves the school's clock. Signed test identities keep real time, or they would expire."""
    monkeypatch.setattr(clock, "now", lambda: instant)
    monkeypatch.setattr(auth, "clock", SimpleNamespace(now=lambda: datetime.now(UTC)))


class Camp:
    def __init__(self, client, db) -> None:
        self.client, self.db = client, db
        self.school = School(client)
        self.hall = self.school.post(
            "/rooms", building_id=self.school.main, name="Sál", capacity=20, is_hall=True
        )["id"]
        self.first = monday(8)

    def draft(self, **change) -> str:
        body = {
            "name_cs": "Letní kurz",
            "name_en": "Summer course",
            "first_day": str(self.first),
            "teacher_id": self.school.teacher,
            "price": 3000,
        } | change
        return self.school.post("/summer/courses", **body)["id"]

    def course(self, **change) -> str:
        ident = self.draft(**change)
        self.school.post(f"/summer/courses/{ident}/publish")
        return ident

    def decide_at(self) -> datetime:
        return rules.decide_at(self.first, datetime.min.time().replace(hour=9))

    def family(self, born: date = TEN) -> tuple[str, dict, str]:
        """Returns (family id, the parent's headers, the child's id)."""
        student, family = self.school.student(str(born))
        return family, testing.headers("parent", family_id=family), student

    def hold(self, course: str, headers: dict, student: str, expect: int = 201):
        answer = self.client.post(
            f"/summer/courses/{course}/bookings", json={"student_id": student}, headers=headers
        )
        assert answer.status_code == expect, answer.text
        return answer.json().get("booking_id", answer.json().get("code"))

    def deliver(self, handler, name: str, data: dict) -> None:
        testing.deliver(self.db, shared, handler, name, data)

    def payment(self, booking: str, paid_at: datetime | None = None, payment: str | None = None):
        with self.db.transaction() as session:
            found = session.get(SummerBooking, uuid.UUID(booking))
            assert found
            price = session.get(SummerCourse, found.course_id).price
            course, family = str(found.course_id), str(found.family_id)
        return {
            "booking_id": booking,
            "payment_id": payment or str(uuid.uuid4()),
            "course_id": course,
            "family_id": family,
            "amount": price,
            "paid_at": (paid_at or clock.now()).isoformat(),
            "snapshot": {},
        }

    def pay(self, booking: str, **kwargs) -> dict:
        data = self.payment(booking, **kwargs)
        self.deliver(events.paid, "summer_paid", data)
        return data

    def book(self, course: str, born: date = TEN) -> tuple[str, dict, str]:
        """A paid booking: (booking id, the parent's headers, family id)."""
        family, headers, student = self.family(born)
        booking = self.hold(course, headers, student)
        self.pay(booking)
        return booking, headers, family

    def state(self, booking: str) -> str:
        with self.db.transaction() as session:
            return session.get(SummerBooking, uuid.UUID(booking)).state

    def detail(self, course: str) -> dict:
        answer = self.client.get(f"/summer/courses/{course}", headers=testing.headers("office"))
        assert answer.status_code == 200, answer.text
        return answer.json()

    def published(self, name: str) -> list[dict]:
        return testing.published(self.db, shared, name)


SECOND = timedelta(seconds=1)
