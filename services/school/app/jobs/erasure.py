"""One year after a family leaves, its personal data goes (FR-044).

Lesson rows stay, without names or notes, for teachers' pay and the statistics."""

import uuid
from collections.abc import Callable
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.db.models import (
    Application,
    ConcertItem,
    Contact,
    Family,
    Participant,
    Student,
    SummerSignup,
    shared,
)
from app.domain import journal
from common import clock, events
from common.db import Database
from common.web import ApiError

KEPT = timedelta(days=365)
GONE = "—"

Balance = Callable[[uuid.UUID], dict[str, Any]]


def money_owed(balance: dict[str, Any]) -> bool:
    return Decimal(balance["owed"]) != 0 or balance["credit"] != 0


def due_families(session: Session) -> list[Family]:
    query = select(Family).where(
        Family.erased_at.is_(None),
        Family.left_on.is_not(None),
        Family.left_on <= clock.today() - KEPT,
    )
    return list(session.scalars(query))


def erase(session: Session, family: Family) -> None:
    emails = list(session.scalars(select(Contact.email).where(Contact.family_id == family.id)))
    students = list(session.scalars(select(Student.id).where(Student.family_id == family.id)))
    session.execute(
        delete(Application).where(
            (Application.family_id == family.id) | Application.email.in_(emails)
        )
    )
    session.execute(
        delete(SummerSignup).where(
            (SummerSignup.family_id == family.id) | SummerSignup.email.in_(emails)
        )
    )
    session.execute(delete(Contact).where(Contact.family_id == family.id))
    session.execute(delete(ConcertItem).where(ConcertItem.student_id.in_(students)))
    session.execute(update(Participant).where(Participant.student_id.in_(students)).values(note=""))
    session.execute(
        update(Student)
        .where(Student.family_id == family.id)
        .values(name=GONE, birth_date=date(1900, 1, 1), plays="", photo_consent=False)
    )
    family.erased_at = clock.now()
    journal.erased(family.id)
    events.publish(session, shared, "family_erased", {"family_id": family.id})


def drop_closed_applications(session: Session) -> None:
    """Applications that did not lead to joining go a year after they closed."""
    session.execute(
        delete(Application).where(
            Application.state.in_(("declined", "withdrawn")),
            Application.closed_at <= clock.now() - KEPT,
        )
    )


def run(db: Database, balance: Balance) -> int:
    with db.transaction() as session:
        drop_closed_applications(session)
        families = [f.id for f in due_families(session)]
    erased = 0
    for family_id in families:
        try:
            owed = money_owed(balance(family_id))
        except ApiError:
            continue  # billing is not answering: next time
        if owed:
            continue  # the office sees it on the list first
        with db.transaction() as session:
            family = session.get(Family, family_id, with_for_update=True)
            if family and family.erased_at is None:
                erase(session, family)
                erased += 1
    return erased
