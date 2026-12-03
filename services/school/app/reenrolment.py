"""Re-enrolment: current students confirm the same time and teacher for the next term.

A pending confirmation holds its place until the round's deadline (`timetable` and
`joining.seats_taken` read it). All changes run under `timetable.lock`.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from songthrush_common import clock
from songthrush_common.errors import ApiError

from . import joining, lessons, timetable
from .models import (
    ClassGroup,
    Confirmation,
    Course,
    Enrolment,
    Family,
    ReenrolmentRound,
    SchoolYear,
    Student,
    Term,
)


def previous_term(session: Session, term: Term) -> Term | None:
    """The latest term that ends before `term` starts."""
    return session.scalar(
        select(Term).where(Term.ends_on < term.starts_on).order_by(Term.ends_on.desc()).limit(1)
    )


def _same_group(session: Session, enrolment: Enrolment, term: Term) -> uuid.UUID | None:
    return session.scalar(
        select(ClassGroup.id)
        .where(
            ClassGroup.term_id == term.id,
            ClassGroup.course_id == enrolment.course_id,
            ClassGroup.teacher_id == enrolment.teacher_id,
            ClassGroup.room_id == enrolment.room_id,
            ClassGroup.weekday == enrolment.weekday,
            ClassGroup.starts_at == enrolment.starts_at,
            ClassGroup.minutes == enrolment.minutes,
        )
        .limit(1)
    )


def _needs(course: Course) -> timetable.Needs:
    return timetable.Needs(course.kind, course.instrument, course.size_limit)


def _dates(session: Session, enrolment: Enrolment, term: Term) -> list:
    dates = timetable.weekly_dates(session, term, enrolment.weekday, term.starts_on)
    if not dates:
        raise ApiError(422, "start_date_invalid", "No lesson date in the term")
    return dates


def _copy_group(session: Session, enrolment: Enrolment, term: Term) -> uuid.UUID:
    """The same slot in `term`, made if there is none; `ApiError` if it cannot be."""
    if found := _same_group(session, enrolment, term):
        return found
    group_id = uuid.uuid4()
    timetable.place(
        session,
        _needs(session.get(Course, enrolment.course_id)),
        teacher_id=enrolment.teacher_id,
        room_id=enrolment.room_id,
        start=enrolment.starts_at,
        minutes=enrolment.minutes,
        dates=_dates(session, enrolment, term),
        course_id=enrolment.course_id,
        group_id=group_id,
        new_group=True,
    )
    session.add(
        ClassGroup(
            id=group_id,
            course_id=enrolment.course_id,
            term_id=term.id,
            teacher_id=enrolment.teacher_id,
            room_id=enrolment.room_id,
            weekday=enrolment.weekday,
            starts_at=enrolment.starts_at,
            minutes=enrolment.minutes,
        )
    )
    session.flush()
    return group_id


def _check_place(
    session: Session,
    confirmation: Confirmation,
    enrolment: Enrolment,
    term: Term,
    group_id: uuid.UUID | None,
) -> None:
    """Whether the next term's place can be taken now. Without `group_id` a group
    enrolment is checked as a group still to be made."""
    course = session.get(Course, enrolment.course_id)
    if group_id is not None and course.size_limit is not None:
        taken = joining.seats_taken(session, group_id, ignore_confirmation=confirmation.id)
        if taken >= course.size_limit:
            raise ApiError(409, "group_full", "The group is full")
    new_group = enrolment.group_id is not None and group_id is None
    timetable.place(
        session,
        _needs(course),
        teacher_id=enrolment.teacher_id,
        room_id=enrolment.room_id,
        start=enrolment.starts_at,
        minutes=enrolment.minutes,
        dates=_dates(session, enrolment, term),
        course_id=course.id,
        student_ids=[enrolment.student_id],
        group_id=uuid.uuid4() if new_group else group_id,
        new_group=new_group,
        ignore_confirmation=confirmation.id,
    )


def _propose(session: Session, enrolment: Enrolment, term: Term) -> None:
    """A pending confirmation for `term`, unless there is one or the place is had."""
    for model_filter in (
        select(Confirmation.id).where(
            Confirmation.enrolment_id == enrolment.id, Confirmation.term_id == term.id
        ),
        select(Enrolment.id).where(
            Enrolment.application_id == enrolment.application_id,
            Enrolment.term_id == term.id,
            Enrolment.status == "active",
        ),
    ):
        if session.scalar(model_filter.limit(1)):
            return
    group_id = None
    if enrolment.group_id is not None:
        try:
            group_id = _copy_group(session, enrolment, term)
        except ApiError:
            pass  # reported to the office; confirming tries again
    session.add(
        Confirmation(
            enrolment_id=enrolment.id, term_id=term.id, group_id=group_id, status="pending"
        )
    )
    session.flush()


def on_enrolled(session: Session, enrolment: Enrolment) -> None:
    """An enrolment made during an open round is asked to confirm too."""
    rounds = session.scalars(
        select(ReenrolmentRound).where(ReenrolmentRound.deadline >= clock.today())
    ).all()
    for current in rounds:
        term = session.get(Term, current.term_id)
        previous = previous_term(session, term)
        if previous is not None and previous.id == enrolment.term_id:
            _propose(session, enrolment, term)


def expire(session: Session) -> None:
    """The `expire-reenrolments` job: unconfirmed places are free after the deadline."""
    timetable.lock(session)
    passed = select(ReenrolmentRound.term_id).where(ReenrolmentRound.deadline < clock.today())
    for confirmation in session.scalars(
        select(Confirmation).where(
            Confirmation.status == "pending", Confirmation.term_id.in_(passed)
        )
    ):
        confirmation.status, confirmation.decided_at = "expired", clock.now()


def open_round(session: Session, term: Term, deadline) -> None:
    """Open confirmation for `term`, or move the deadline of what is still pending."""
    timetable.lock(session)
    previous = previous_term(session, term)
    if previous is None:
        raise ApiError(422, "no_previous_term", "There is no term before this one")
    if not clock.today() <= deadline < term.starts_on:
        raise ApiError(422, "deadline_invalid", "The date is past or not before the term")
    expire(session)  # a passed deadline is not revived
    current = session.get(ReenrolmentRound, term.id)
    if current is None:
        session.add(ReenrolmentRound(term_id=term.id, deadline=deadline))
    else:
        current.deadline = deadline
    session.flush()
    enrolments = session.scalars(
        select(Enrolment)
        .where(Enrolment.term_id == previous.id, Enrolment.status == "active")
        .order_by(Enrolment.created_at, Enrolment.id)
    ).all()
    for enrolment in enrolments:
        _propose(session, enrolment, term)


def status_of(session: Session, confirmation: Confirmation) -> str:
    """"pending" turns "expired" the day after the deadline, before the job says so."""
    deadline = session.get(ReenrolmentRound, confirmation.term_id).deadline
    if confirmation.status == "pending" and deadline < clock.today():
        return "expired"
    return confirmation.status


def find(session: Session, enrolment_id: uuid.UUID, family_id: uuid.UUID | None = None):
    """The latest confirmation of an enrolment (with `family_id`, of that family only)."""
    timetable.lock(session)
    query = (
        select(Confirmation)
        .join(Term, Term.id == Confirmation.term_id)
        .join(Enrolment, Enrolment.id == Confirmation.enrolment_id)
        .join(Student, Student.id == Enrolment.student_id)
        .where(Confirmation.enrolment_id == enrolment_id)
        .order_by(Term.starts_on.desc())
        .limit(1)
    )
    if family_id is not None:
        query = query.where(Student.family_id == family_id)
    confirmation = session.scalar(query)
    if confirmation is None:
        raise ApiError(404, "reenrolment_not_found", "Nothing to confirm")
    return confirmation


def _must_be_pending(session: Session, confirmation: Confirmation) -> None:
    if status_of(session, confirmation) != "pending":
        raise ApiError(409, "reenrolment_closed", "Decided already or past the date")


def confirm(session: Session, confirmation: Confirmation) -> None:
    """The next term's enrolment: same teacher, time and room, with its lessons."""
    _must_be_pending(session, confirmation)
    old = session.get(Enrolment, confirmation.enrolment_id)
    student = session.get(Student, old.student_id)
    joining.must_be_active(session.get(Family, student.family_id))
    term = session.get(Term, confirmation.term_id)
    group_id = None
    if old.group_id is not None:
        group_id = confirmation.group_id or _copy_group(session, old, term)
    _check_place(session, confirmation, old, term, group_id)
    enrolment = Enrolment(
        application_id=old.application_id,
        student_id=old.student_id,
        course_id=old.course_id,
        term_id=term.id,
        group_id=group_id,
        teacher_id=old.teacher_id,
        room_id=old.room_id,
        weekday=old.weekday,
        starts_at=old.starts_at,
        minutes=old.minutes,
        start_date=term.starts_on,
        status="active",
    )
    session.add(enrolment)
    session.flush()
    confirmation.group_id = group_id
    confirmation.status, confirmation.decided_at = "confirmed", clock.now()
    confirmation.new_enrolment_id = enrolment.id
    session.flush()
    lessons.sync(session, enrolment)
    on_enrolled(session, enrolment)


def decline(session: Session, confirmation: Confirmation) -> None:
    _must_be_pending(session, confirmation)
    confirmation.status, confirmation.decided_at = "declined", clock.now()
    session.flush()


def row(session: Session, confirmation: Confirmation) -> dict:
    enrolment = session.get(Enrolment, confirmation.enrolment_id)
    term = session.get(Term, confirmation.term_id)
    student = session.get(Student, enrolment.student_id)
    return {
        "enrolment_id": str(enrolment.id),
        "student_name": student.name,
        "course": joining.course_brief(session.get(Course, enrolment.course_id)),
        "term": {
            "id": str(term.id),
            "number": term.number,
            "year_name": session.get(SchoolYear, term.year_id).name,
            "start": term.starts_on,
            "end": term.ends_on,
        },
        "deadline": session.get(ReenrolmentRound, term.id).deadline,
        "status": status_of(session, confirmation),
        "weekday": enrolment.weekday,
        "start": enrolment.starts_at.strftime("%H:%M"),
        "minutes": enrolment.minutes,
        **joining.place_row(session, enrolment.teacher_id, enrolment.room_id),
    }


def problem(session: Session, confirmation: Confirmation) -> str | None:
    """Why a pending place could not be confirmed now, for the office."""
    if status_of(session, confirmation) != "pending":
        return None
    enrolment = session.get(Enrolment, confirmation.enrolment_id)
    term = session.get(Term, confirmation.term_id)
    group_id = None
    if enrolment.group_id is not None:
        group_id = confirmation.group_id or _same_group(session, enrolment, term)
    try:
        _check_place(session, confirmation, enrolment, term, group_id)
    except ApiError as error:
        return error.code
    return None
