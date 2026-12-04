"""Keep billing's copies of families, the school year, prices, places and lessons."""

from collections.abc import Callable
from datetime import date
from typing import Any

from sqlalchemy.orm import Session

from billing.models import Credit, Family, Lesson, Place, Price, Teacher, Term
from common.events import Handler

# Invoicing wants to know when a family has something new to pay.
ON_NEW_CHARGE: list[Callable[[Session, str, str], None]] = []


def copy(session: Session, model: Any, key: str, values: dict[str, Any]) -> Any:
    item = session.get(model, key) or model(id=key)
    for name, value in values.items():
        if name != "id" and name in model.__table__.columns:
            setattr(item, name, value)
    session.add(item)
    session.flush()
    return item


def family_saved(session: Session, p: dict[str, Any]) -> None:
    copy(session, Family, p["id"], p)


def year_saved(session: Session, p: dict[str, Any]) -> None:
    for term in p["terms"]:
        copy(session, Term, term["id"], {
            "year_id": p["id"], "year_name": p["name"], "number": term["number"],
            "start": date.fromisoformat(term["start"]), "end": date.fromisoformat(term["end"]),
        })


def price_saved(session: Session, p: dict[str, Any]) -> None:
    copy(session, Price, p["id"], p)


def place_saved(session: Session, p: dict[str, Any]) -> None:
    place = copy(session, Place, p["id"], p)
    if place.status == "active":
        for hook in ON_NEW_CHARGE:
            hook(session, place.family_id, place.term_id)


def money_back_owed(session: Session, p: dict[str, Any]) -> None:
    if session.get(Credit, p["id"]) is None:
        session.add(Credit(
            id=p["id"], family_id=p["family_id"], kind="lesson", place_id=p["place_id"],
            lesson_date=date.fromisoformat(p["lesson_date"]),
        ))


def account_changed(session: Session, p: dict[str, Any]) -> None:
    if p["role"] == "teacher":
        copy(session, Teacher, p["id"], {"name": p["name"]})


def lesson_saved(session: Session, p: dict[str, Any]) -> None:
    copy(session, Lesson, p["id"], {**p, "date": date.fromisoformat(p["date"])})


def lesson_removed(session: Session, p: dict[str, Any]) -> None:
    lesson = session.get(Lesson, p["id"])
    if lesson:
        session.delete(lesson)


HANDLERS: dict[str, Handler] = {
    "family.saved": family_saved,
    "year.saved": year_saved,
    "price.saved": price_saved,
    "place.saved": place_saved,
    "moneyback.owed": money_back_owed,
    "account.created": account_changed,
    "account.changed": account_changed,
    "lesson.saved": lesson_saved,
    "lesson.removed": lesson_removed,
}
