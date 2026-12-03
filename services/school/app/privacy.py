"""A family's data in school: what the export holds, and its erasure a year after the
family left.

The family, its children and its enrolments stay as empty rows, so that lessons, pay and
the numbers stay as they were; `families.erased_at` marks them. Erasure runs under
`timetable.lock`.
"""

import logging
import uuid
from collections.abc import Iterable
from datetime import timedelta

from sqlalchemy import delete, or_, select, update
from sqlalchemy.orm import Session

from songthrush_common import clock, erasure, events, outbox

from . import rules, timetable
from .models import (
    Application,
    Concert,
    ConcertItem,
    Confirmation,
    Enrolment,
    Family,
    FamilyBlock,
    Lesson,
    LessonClash,
    LessonStudent,
    Offer,
    PastSlot,
    Refund,
    Student,
    Trial,
)

log = logging.getLogger("songthrush.privacy")

# Every table is one or the other; a test fails when a new one is in neither.
FAMILY_TABLES = frozenset(
    {
        "families",
        "students",
        "applications",
        "trials",
        "offers",
        "enrolments",
        "past_slots",  # a group's rows are nobody's personal data
        "lesson_clashes",
        "lesson_students",
        "refunds",
        "confirmations",
        "family_blocks",
        "concert_items",
        "outbox",
    }
)
OTHER_TABLES = frozenset(
    {
        "school_years",
        "terms",
        "breaks",
        "buildings",
        "opening_hours",
        "rooms",
        "courses",
        "prices",
        "teachers",
        "availability",
        "class_groups",
        "lessons",  # no personal fields: who attends is in lesson_students
        "makeup_times",
        "month_locks",
        "reenrolment_rounds",
        "concerts",  # no personal fields: who performs is in concert_items
        "concert_cancellations",
        "apply_attempts",  # addresses of no family, forgotten within the hour
        "inbox",
        "alembic_version",
    }
)


def _ids(session: Session, family_id: uuid.UUID) -> tuple[list, list, list]:
    """The family's students, applications and enrolments, as ids."""
    students = list(session.scalars(select(Student.id).where(Student.family_id == family_id)))
    applications = list(
        session.scalars(select(Application.id).where(Application.student_id.in_(students)))
    )
    enrolments = list(
        session.scalars(select(Enrolment.id).where(Enrolment.student_id.in_(students)))
    )
    return students, applications, enrolments


# --- export ------------------------------------------------------------------------------


def export(session: Session, family: Family) -> dict:
    students, applications, enrolments = _ids(session, family.id)

    def where(model, *conditions, without=()):
        query = select(model).where(*conditions).order_by(*model.__table__.primary_key.columns)
        return erasure.records(session.scalars(query), without)

    return {
        "families": [erasure.record(family)],
        "students": where(Student, Student.id.in_(students)),
        "applications": where(Application, Application.id.in_(applications)),
        "trials": where(Trial, Trial.application_id.in_(applications)),
        "offers": where(Offer, Offer.application_id.in_(applications)),
        "enrolments": where(Enrolment, Enrolment.id.in_(enrolments)),
        # The lessons its children attend; of the others in them, nothing.
        "lessons": where(
            Lesson,
            Lesson.id.in_(
                select(LessonStudent.lesson_id).where(LessonStudent.student_id.in_(students))
            ),
        ),
        "past_slots": where(PastSlot, PastSlot.enrolment_id.in_(enrolments)),
        "lesson_clashes": where(LessonClash, LessonClash.enrolment_id.in_(enrolments)),
        "lesson_students": where(LessonStudent, LessonStudent.student_id.in_(students)),
        "refunds": where(Refund, Refund.family_id == family.id),
        "confirmations": where(Confirmation, Confirmation.enrolment_id.in_(enrolments)),
        "family_blocks": where(FamilyBlock, FamilyBlock.family_id == family.id),
        "concerts": where(
            Concert,
            Concert.id.in_(
                select(ConcertItem.concert_id).where(ConcertItem.student_id.in_(students))
            ),
        ),
        "concert_items": where(ConcertItem, ConcertItem.student_id.in_(students)),
        "events": outbox.family_events(session, family.id),
    }


# --- erasure -----------------------------------------------------------------------------


def erase(session: Session, family: Family) -> None:
    """Blank or delete what is personal and say `school.family_erased`, once."""
    students, applications, enrolments = _ids(session, family.id)
    kept = set()  # applications an enrolment refers to
    for enrolment in session.scalars(select(Enrolment).where(Enrolment.id.in_(enrolments))):
        enrolment.status, enrolment.published = "ended", None
        kept.add(enrolment.application_id)
    session.execute(
        delete(Confirmation).where(
            or_(
                Confirmation.enrolment_id.in_(enrolments),
                Confirmation.new_enrolment_id.in_(enrolments),
            )
        )
    )
    for model in (Trial, Offer):
        session.execute(delete(model).where(model.application_id.in_(applications)))
    for application in session.scalars(
        select(Application).where(Application.id.in_(applications))
    ):
        if application.id in kept:
            application.days, application.times, application.experience = [], "", ""
        else:
            session.delete(application)
    session.execute(
        update(LessonStudent)
        .where(LessonStudent.student_id.in_(students))
        .values(note="", excused_at=None)
    )
    session.execute(delete(FamilyBlock).where(FamilyBlock.family_id == family.id))
    for model in (PastSlot, LessonClash):
        session.execute(delete(model).where(model.enrolment_id.in_(enrolments)))
    session.execute(delete(ConcertItem).where(ConcertItem.student_id.in_(students)))
    for student in session.scalars(select(Student).where(Student.id.in_(students))):
        student.name = rules.ERASED_STUDENT
        student.birth_date = rules.ERASED_BIRTH_DATE
        student.adult_self = student.photo_consent = False
    family.name = family.parent_name = family.phone = family.address = ""
    family.email = f"erased-{family.id}@invalid"  # the address column is unique
    family.status = "left"
    family.erased_at = clock.now()
    session.flush()
    outbox.forget_family(session, family.id, keep=("school.family_erased",))
    outbox.publish(session, "school.family_erased", {"family_id": family.id})


def erase_listed(session: Session, family_ids: Iterable[uuid.UUID]) -> int:
    """After a restore: erase again the families that had been erased since the backup,
    whatever status the restored row has. Unknown and already erased ones are skipped.
    Returns how many were erased."""
    from . import office_api  # the one way a family leaves; not at import time

    timetable.lock(session)
    count = 0
    for family_id in sorted(set(family_ids), key=str):
        family = session.get(Family, family_id, with_for_update=True)
        if family is None or family.erased_at is not None:
            continue
        # A backup from before the family left: its places and lessons ahead go first.
        if family.status != "left":
            office_api.mark_left(family.id, session)
        erase(session, family)
        count += 1
    return count


def erase_families(session: Session) -> None:
    """The `erase-families` job: every family that left a year ago and is still away."""
    timetable.lock(session)  # marking left or returned takes it too
    today = clock.today()
    due = session.scalars(
        select(Family)
        .where(Family.status == "left", Family.erased_at.is_(None), Family.left_at.is_not(None))
        .order_by(Family.id)
        .with_for_update()
    ).all()
    for family in due:
        if rules.erasure_date(family.left_at.astimezone(clock.PRAGUE).date()) <= today:
            erase(session, family)


# A pass this long after an erasure has also seen what other services still sent.
SETTLED_AFTER = timedelta(days=1)


def clear_stream(session: Session, nats_url: str) -> None:
    """The `clear-stream` job: take the erased families' messages, and expired sign-in
    links, out of the stream."""
    families = session.scalars(select(Family).where(Family.erased_at.is_not(None))).all()
    erased = {str(family.id) for family in families}
    now = clock.now()
    deleted = events.clear_stream(
        nats_url, lambda e: rules.stream_message_goes(e.type, e.data, erased, now)
    )
    log.info("took %s messages out of the stream", deleted)
    for family in families:
        if family.stream_cleared_at is None and family.erased_at <= now - SETTLED_AFTER:
            family.stream_cleared_at = now
