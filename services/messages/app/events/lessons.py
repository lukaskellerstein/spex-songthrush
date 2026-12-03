"""Cancelled lessons (email, and a text message on the same day) and booked make-ups (FR-038)."""

from datetime import date

from sqlalchemy.orm import Session

from app.domain import families
from app.domain.templates import render
from common import clock
from common.events import Event


def _day(text: str) -> str:
    day = date.fromisoformat(text)
    return f"{day.day}. {day.month}. {day.year}"


def cancelled(session: Session, event: Event) -> None:
    lessons = event.data["lessons"]
    for family_id in event.data["families"]:
        family = families.contacts_of(session, family_id)
        language = family.language
        lines, today = [], []
        for lesson in lessons:
            names = [s["name"] for s in lesson["students"] if s["family_id"] == family_id]
            if not names:
                continue
            line = (
                f"{', '.join(names)}: {lesson[f'course_{language}']}, {_day(lesson['day'])} "
                f"{lesson['start']}, {lesson['teacher']}"
            )
            lines.append(line)
            # "Same day" is the Prague date on which the message is made.
            if date.fromisoformat(lesson["day"]) == clock.today():
                today.append(line)
        if not lines:
            continue
        key = f"cancelled-{event.id}-{family_id}"
        subject, body = render("cancellation_email", language, {"lessons": "\n".join(lines)})
        families.email(session, family, "cancellation_email", key, subject, body)
        if today:
            _, text = render("cancellation_sms", language, {"lessons": "; ".join(today)})
            families.sms(session, family, "cancellation_sms", key, text)


def makeup_booked(session: Session, event: Event) -> None:
    data = event.data
    family = families.contacts_of(session, data["family_id"])
    language = family.language
    values = {
        "child": data["child"],
        "course": data[f"course_{language}"],
        "teacher": data["teacher"],
        "day": _day(data["day"]),
        "start": data["start"],
    }
    subject, body = render("makeup_booked", language, values)
    families.email(session, family, "makeup_booked", f"makeup-{data['booking_id']}", subject, body)
