"""Events billing listens to: school's and identity's, kept as projections (AD-5)."""

import uuid
from datetime import date

from sqlalchemy.orm import Session

from songthrush_common import erasure
from songthrush_common.consumer import Subscription
from songthrush_common.events import Envelope

from . import invoicing, privacy
from .models import Enrolment, Family, Teacher, Term


def _newer(session: Session, model, key: uuid.UUID, column: str, version: int):
    """The row to write, new or older than `version`; None for an old or repeated event."""
    row = session.get(model, key, with_for_update=True)
    if row is None:
        row = model(**{column: key})
        session.add(row)
    elif version <= row.version:
        return None
    row.version = version
    return row


def family_changed(session: Session, envelope: Envelope) -> None:
    data = envelope.data
    if erasure.erased(session, data["family_id"]):
        return
    family = _newer(
        session, Family, uuid.UUID(data["family_id"]), "family_id", int(data["version"])
    )
    if family is None:
        return
    for name in ("name", "parent_name", "email", "phone", "language", "address", "status"):
        setattr(family, name, data.get(name) or "")


def enrolment_changed(session: Session, envelope: Envelope) -> None:
    data = envelope.data
    if erasure.erased(session, data["family_id"]):
        return
    enrolment = _newer(
        session,
        Enrolment,
        uuid.UUID(data["enrolment_id"]),
        "enrolment_id",
        int(data["version"]),
    )
    if enrolment is None:
        return
    for name in ("family_id", "student_id", "term_id", "course_id"):
        setattr(enrolment, name, uuid.UUID(data[name]))
    for name in (
        "student_name",
        "term_name",
        "course_name",
        "kind",
        "term_price",
        "lessons_total",
        "lessons_billable",
        "status",
    ):
        setattr(enrolment, name, data[name])
    enrolment.term_start = date.fromisoformat(data["term_start"])
    enrolment.term_end = date.fromisoformat(data["term_end"])
    # Missing in events sent before these fields existed.
    for name in ("year_name", "term_number", "course_name_cs", "course_name_en"):
        setattr(enrolment, name, data.get(name))
    end = data.get("end_date")  # only when set
    enrolment.end_date = date.fromisoformat(end) if end else None


def term_changed(session: Session, envelope: Envelope) -> None:
    data = envelope.data
    term = _newer(session, Term, uuid.UUID(data["term_id"]), "term_id", int(data["version"]))
    if term is None:
        return
    term.year_name = data["year_name"]
    term.number = data["number"]
    term.starts_on = date.fromisoformat(data["start"])
    term.ends_on = date.fromisoformat(data["end"])


def refund_due(session: Session, envelope: Envelope) -> None:
    invoicing.add_credit(session, envelope.data)


def family_erased(session: Session, envelope: Envelope) -> None:
    privacy.erase(session, uuid.UUID(envelope.data["family_id"]))


def account_changed(session: Session, envelope: Envelope) -> None:
    """Teachers' names, for their rates; other accounts are not billing's concern."""
    data = envelope.data
    if data["role"] != "teacher":
        return
    teacher = _newer(session, Teacher, uuid.UUID(data["account_id"]), "id", int(data["version"]))
    if teacher is None:
        return
    teacher.name = data["name"]
    teacher.active = bool(data["active"])


SUBSCRIPTIONS = [
    Subscription("identity.account_changed", account_changed),
    Subscription("school.family_changed", family_changed),
    Subscription("school.family_erased", family_erased),
    Subscription("school.enrolment_changed", enrolment_changed),
    Subscription("school.term_changed", term_changed),
    Subscription("school.refund_due", refund_due),
]
