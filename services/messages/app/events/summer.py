"""Emails about a summer place: booked, paid for nothing, or the course cancelled."""

from collections.abc import Callable
from datetime import date

from sqlalchemy.orm import Session

from app.domain import families
from app.domain.templates import render
from common.events import Event

Handler = Callable[[Session, Event], None]


def _day(text: str) -> str:
    day = date.fromisoformat(text)
    return f"{day.day}. {day.month}. {day.year}"


def _name(data: dict, language: str) -> str:
    return data["name_en"] if language == "en" else data["name_cs"]


def handlers(public_url: str) -> tuple[Handler, Handler, Handler]:
    link = f"{public_url}/summer"

    def booked(session: Session, event: Event) -> None:
        data = event.data
        family = families.contacts_of(session, data["family_id"])
        values = {
            "child": data["child"],
            "course": _name(data, family.language),
            "first": _day(data["first_day"]),
            "last": _day(data["last_day"]),
            "start": data["start"],
            "end": data["end"],
            "room": data["room"],
            "amount": data["amount"],
            "decide": _day(data["decide_on"]),
            "link": link,
        }
        subject, body = render("summer_booked", family.language, values)
        key = f"summer_booked-{data['booking_id']}-{data['payment_id']}"
        families.email(session, family, "summer_booked", key, subject, body)

    def refused(session: Session, event: Event) -> None:
        data = event.data
        family = families.contacts_of(session, data["family_id"])
        values = {
            "child": data["child"],
            "course": _name(data, family.language),
            "amount": data["amount"],
            "link": link,
        }
        subject, body = render("summer_refused", family.language, values)
        key = f"summer_refused-{data['payment_id']}"
        families.email(session, family, "summer_cancelled", key, subject, body)

    def cancelled(session: Session, event: Event) -> None:
        data = event.data
        for entry in data["families"]:
            family = families.contacts_of(session, entry["family_id"])
            currency = "CZK" if family.language == "en" else "Kč"
            values: dict[str, object] = {
                "course": _name(data, family.language),
                "first": _day(data["first_day"]),
                "last": _day(data["last_day"]),
                "children": "\n".join(
                    f"- {c['name']}: {c['amount']} {currency}" for c in entry["children"]
                ),
            }
            subject, body = render("summer_cancelled", family.language, values)
            key = f"summer_cancelled-{data['course_id']}-{family.family_id}"
            families.email(session, family, "summer_cancelled", key, subject, body)

    return booked, refused, cancelled
