"""Summer places held by the school, paid on the pretend card page."""

import uuid
from datetime import UTC, datetime
from types import SimpleNamespace

from app.db.models import SummerPayment, shared
from app.events import summer as events
from app.jobs import summer as jobs
from common import auth, clock, testing
from common.web import conflict


def at(monkeypatch, instant: datetime) -> None:
    monkeypatch.setattr(clock, "now", lambda: instant)
    monkeypatch.setattr(auth, "clock", SimpleNamespace(now=lambda: datetime.now(UTC)))


class Stall:
    def __init__(self, client, db, monkeypatch) -> None:
        self.client, self.db = client, db
        self.course = str(uuid.uuid4())
        self.lapsed: set[str] = set()
        monkeypatch.setattr(client.app.state.bus, "request", self._school)

    def _school(self, service, name, data):
        assert (service, name) == ("school", "summer_hold")
        if data["booking_id"] in self.lapsed:
            raise conflict("hold_lapsed")
        return {
            "course_id": self.course,
            "amount": 3000,
            "hold_until": clock.now().isoformat(),
            "snapshot": {
                "student_id": str(uuid.uuid4()),
                "child": "Anička",
                "birth_date": "2017-01-01",
                "contact_name": "Rodič",
                "email": "rodic@example.test",
                "phone": "+420111222333",
                "language": "cs",
                "name_cs": "Letní kurz",
                "name_en": "Summer course",
                "first_day": "2027-07-12",
            },
        }

    def parent(self, family: str | None = None):
        family = family or str(uuid.uuid4())
        return family, testing.headers("parent", family_id=family)

    def start(self, headers, booking: str | None = None, expect: int = 201):
        booking = booking or str(uuid.uuid4())
        answer = self.client.post(f"/summer/bookings/{booking}/card-payments", headers=headers)
        assert answer.status_code == expect, answer.text
        return booking, answer.json()

    def press(self, started: dict, headers, action: str = "pay") -> None:
        answer = self.client.post(
            f"{started['redirect_url'].removeprefix('/api/billing')}/{action}",
            headers=headers,
            follow_redirects=False,
        )
        assert answer.status_code == 303, answer.text

    def paid(self, action: str = "pay") -> tuple[str, str, str, dict]:
        """(booking, payment, family, headers) of a successful payment."""
        family, headers = self.parent()
        booking, started = self.start(headers)
        self.press(started, headers, action)
        return booking, started["id"], family, headers

    def deliver(self, handler, name: str, **data) -> None:
        testing.deliver(self.db, shared, handler, name, data)

    def refund_due(self, payment: str, reason: str = "course_cancelled") -> None:
        with self.db.transaction() as session:
            booking = session.get(SummerPayment, uuid.UUID(payment)).booking_id
        self.deliver(
            events.refund_due,
            "summer_refund_due",
            booking_id=str(booking),
            payment_id=payment,
            reason=reason,
            by="system",
        )

    def run(self) -> None:
        jobs.run(self.db, self.client.app.state.cards)

    def money(self) -> list[dict]:
        headers = testing.headers("office")
        return self.client.get(f"/summer/courses/{self.course}/money", headers=headers).json()

    def attention(self) -> dict:
        return self.client.get("/summer/attention", headers=testing.headers("office")).json()

    def published(self, name: str) -> list[dict]:
        return testing.published(self.db, shared, name)
