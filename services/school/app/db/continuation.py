"""Going on to the next term, and leaving (FR-014 to FR-016)."""

import uuid
from datetime import date, timedelta
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db import holds, publish, timetable
from app.db.models import Course, Enrolment, Group, Lesson, Participant, Student, Term
from common import clock
from common.web import ApiError, conflict

# Term invoices go out this many days before the term starts (FR-025).
INVOICING_LEAD = timedelta(days=14)


def _previous_term(session: Session, term: Term) -> Term:
    found = session.scalar(
        select(Term).where(Term.first_day < term.first_day).order_by(Term.first_day.desc()).limit(1)
    )
    if found is None:
        raise conflict("no_previous_term")
    return found


def _same_group(session: Session, old: Group, term: Term) -> Group:
    found = session.scalar(
        select(Group).where(
            Group.term_id == term.id,
            Group.course_id == old.course_id,
            Group.teacher_id == old.teacher_id,
            Group.weekday == old.weekday,
            Group.start == old.start,
        )
    )
    if found:
        return found
    course = session.get(Course, old.course_id)
    assert course
    return timetable.create_group(
        session,
        course=course,
        term=term,
        slot=timetable.Slot(old.teacher_id, old.room_id, old.start),
        weekday=old.weekday,
        size_limit=old.size_limit,
        min_age=old.min_age,
        max_age=old.max_age,
    )


def _offer(session: Session, old: Enrolment, term: Term) -> None:
    student = session.get(Student, old.student_id)
    assert student
    if old.group_id:
        group = session.get(Group, old.group_id)
        assert group
        timetable.enrol_group(
            session,
            student=student,
            group=_same_group(session, group, term),
            state="awaiting_confirmation",
            previous_id=old.id,
        )
        return
    course = session.get(Course, old.course_id)
    assert course and old.teacher_id and old.room_id and old.start and old.weekday is not None
    timetable.enrol_individual(
        session,
        student=student,
        course=course,
        term=term,
        slot=timetable.Slot(old.teacher_id, old.room_id, old.start),
        weekday=old.weekday,
        state="awaiting_confirmation",
        previous_id=old.id,
    )


def open_confirmation(session: Session, term: Term, confirm_by: date) -> dict[str, Any]:
    """Holds the same time in the new term for everyone studying in the one before."""
    timetable.lock(session)
    if confirm_by < clock.today():
        raise conflict("confirm_by_past")
    if confirm_by >= term.first_day - INVOICING_LEAD:
        raise conflict("confirm_by_too_late")
    previous = _previous_term(session, term)
    term.confirm_by = confirm_by
    publish.term_changed(session, term)
    done = select(Enrolment.previous_id).where(
        Enrolment.term_id == term.id, Enrolment.previous_id.is_not(None)
    )
    query = select(Enrolment).where(
        Enrolment.term_id == previous.id,
        Enrolment.state == "active",
        Enrolment.id.not_in(done),
    )
    offered, skipped = 0, []
    for old in session.scalars(query).all():
        try:
            with session.begin_nested():
                _offer(session, old, term)
            offered += 1
        except ApiError as error:
            # Too old for the group, or the time has been given away: the office decides.
            student = session.get(Student, old.student_id)
            assert student
            skipped.append({"student": student.name, "reason": error.code})
    return {"offered": offered, "skipped": skipped}


def confirm(session: Session, enrolment: Enrolment, by_parent: bool) -> None:
    timetable.lock(session)
    session.refresh(enrolment)
    term = session.get(Term, enrolment.term_id)
    assert term
    if enrolment.state != "awaiting_confirmation":
        raise conflict("cannot_change")
    if by_parent and term.confirm_by and clock.today() > term.confirm_by:
        raise conflict("confirmation_closed")
    student = session.get(Student, enrolment.student_id)
    assert student
    holds.refuse(session, student.family_id)
    enrolment.state = "active"
    timetable.publish_enrolment(session, enrolment)


def lapse(session: Session) -> int:
    """Releases the places not confirmed by the date."""
    timetable.lock(session)
    query = (
        select(Enrolment)
        .join(Term, Term.id == Enrolment.term_id)
        .where(Enrolment.state == "awaiting_confirmation", Term.confirm_by < clock.today())
    )
    found = session.scalars(query).all()
    for enrolment in found:
        timetable.release(session, enrolment, "lapsed")
    return len(found)


def leave(session: Session, enrolment: Enrolment) -> None:
    """Future lessons go and the place is free; what already happened or was cancelled stays."""
    timetable.lock(session)
    session.refresh(enrolment)
    if enrolment.state not in timetable.HOLDING:
        raise conflict("cannot_change")
    ahead = session.execute(
        select(Participant.id, Lesson.id)
        .join(Lesson, Lesson.id == Participant.lesson_id)
        .where(
            Participant.enrolment_id == enrolment.id,
            Participant.starts_at > clock.now(),
            Lesson.state == "planned",
            Lesson.kind == "regular",
        )
    ).all()
    participants: list[uuid.UUID] = [p for p, _ in ahead]
    session.execute(delete(Participant).where(Participant.id.in_(participants)))
    if not enrolment.group_id:
        session.execute(delete(Lesson).where(Lesson.id.in_([x for _, x in ahead])))
    enrolment.state = "ended"
    enrolment.ends_on = max(clock.today(), enrolment.starts_on)
    timetable.publish_enrolment(session, enrolment)
