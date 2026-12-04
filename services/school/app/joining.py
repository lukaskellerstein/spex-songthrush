"""Families and applications: what the public, parent and office endpoints share."""

import uuid
from collections.abc import Sequence
from datetime import date, datetime, time

from sqlalchemy import select
from sqlalchemy.orm import Session

from songthrush_common import clock, outbox
from songthrush_common.db import advisory_xact_lock
from songthrush_common.errors import ApiError

from . import rules, timetable
from .api import _flush, _found, _hhmm
from .forms import Contacts, Wishes
from .models import (
    Application,
    Building,
    ClassGroup,
    Confirmation,
    Course,
    Enrolment,
    Family,
    Offer,
    ReenrolmentRound,
    Room,
    Student,
    Teacher,
    Term,
    Trial,
)

OPEN_STATUSES = ("new", "waiting", "offered")

# --- families ----------------------------------------------------------------------------


def lock_email(session: Session, email: str) -> None:
    """One writer at a time per address, so two families cannot be made for it."""
    advisory_xact_lock(session, f"school:family-email:{email}")


def family_by_email(session: Session, email: str, lock: bool = False) -> Family | None:
    """With `lock` the row is held; one being erased meanwhile is then not found."""
    query = select(Family).where(Family.email == email)
    return session.scalar(query.with_for_update() if lock else query)


def email_taken() -> ApiError:
    return ApiError(409, "family_email_taken", "Another family has this email")


def publish_family(session: Session, family: Family) -> None:
    """`school.family_changed` with the whole state, in the caller's transaction."""
    family.version = (family.version or 0) + 1
    session.flush()  # gives a new family its id
    outbox.publish(
        session,
        "school.family_changed",
        {
            "family_id": family.id,
            "name": family.name,
            "parent_name": family.parent_name,
            "email": family.email,
            "phone": family.phone,
            "language": family.language,
            "address": family.address,
            "status": family.status,
            "version": family.version,
        },
    )


def create_family(session: Session, contacts: Contacts, name: str | None = None) -> Family:
    """The caller has locked the email and seen that no family has it."""
    family = Family(
        name=name or contacts.parent_name,
        parent_name=contacts.parent_name,
        email=contacts.email,
        phone=contacts.phone,
        language=contacts.language,
        address=contacts.address,
        status="active",
        version=0,
    )
    session.add(family)
    _flush(session, email_taken())
    publish_family(session, family)
    return family


def change_family(session: Session, family: Family, changes: dict) -> None:
    """Save the family's fields; an event only if something differs."""
    if all(getattr(family, field) == value for field, value in changes.items()):
        return
    if "email" in changes and changes["email"] != family.email:
        lock_email(session, changes["email"])
        if family_by_email(session, changes["email"]):
            raise email_taken()
    for field, value in changes.items():
        setattr(family, field, value)
    _flush(session, email_taken())
    publish_family(session, family)


def must_be_active(family: Family) -> None:
    if family.status == "left":
        raise ApiError(409, "family_left", "The family has left; mark it returned first")


def family_row(family: Family) -> dict:
    return {
        "id": str(family.id),
        "name": family.name,
        "parent_name": family.parent_name,
        "email": family.email,
        "phone": family.phone,
        "language": family.language,
        "address": family.address,
        "status": family.status,
        "left_at": family.left_at,
    }


def student_row(student: Student) -> dict:
    return {
        "id": str(student.id),
        "name": student.name,
        "birth_date": student.birth_date,
        "adult_self": student.adult_self,
        "photo_consent": student.photo_consent,
    }


def students_of(session: Session, family_id: uuid.UUID) -> list[Student]:
    return list(
        session.scalars(
            select(Student)
            .where(Student.family_id == family_id)
            .order_by(Student.created_at, Student.name)
        )
    )


# --- applications ------------------------------------------------------------------------


def group_course(session: Session, course_id: uuid.UUID) -> Course:
    course = session.get(Course, course_id)
    if course is None or course.kind != "group":
        raise ApiError(404, "course_not_found", "No such group course")
    return course


def add_application(session: Session, student: Student, wishes: Wishes) -> Application:
    if wishes.course_id is not None:
        group_course(session, wishes.course_id)
    application = Application(
        student_id=student.id,
        instrument=wishes.instrument,
        course_id=wishes.course_id,
        minutes=wishes.minutes,
        days=sorted(set(wishes.days)),
        times=wishes.times,
        experience=wishes.experience,
        status="new",
    )
    session.add(application)
    session.flush()
    return application


def locked_application(session: Session, application_id: uuid.UUID) -> Application:
    """The application, after the lock under which applications change state."""
    timetable.lock(session)
    return _found(session, Application, application_id, "application_not_found")


def must_be(application: Application, *statuses: str) -> None:
    if application.status not in statuses:
        raise ApiError(
            409, "application_state", "The application's state does not allow this"
        )


def family_of(session: Session, application: Application) -> Family:
    return session.get(Family, session.get(Student, application.student_id).family_id)


def starts_at(day: date, start: time) -> datetime:
    """The moment of a school wall-clock date and time."""
    return datetime.combine(day, start, clock.PRAGUE)


def cancel_future_trials(session: Session, application_id: uuid.UUID) -> None:
    for trial in session.scalars(
        select(Trial).where(Trial.application_id == application_id, Trial.cancelled.is_(False))
    ):
        if starts_at(trial.date, trial.starts_at) > clock.now():
            trial.cancelled = True


def cancel_trial(session: Session, trial: Trial) -> None:
    """The school cancels a trial that has not started (illness, a break), and says so."""
    trial.cancelled = True
    application = session.get(Application, trial.application_id)
    student = session.get(Student, application.student_id)
    family = session.get(Family, student.family_id)
    course = session.get(Course, application.course_id) if application.course_id else None
    what = course_name(course, application.instrument, family.language)
    suffix = "trial lesson" if family.language == "en" else "zkušební lekce"
    session.flush()
    outbox.publish(
        session,
        "school.lesson_cancelled",
        {
            "lesson_id": trial.id,
            "families": [
                {
                    "family_id": family.id,
                    "student_name": student.name,
                    "course_name": f"{what} ({suffix})",
                }
            ],
            "starts_at": starts_at(trial.date, trial.starts_at).isoformat(),
            "teacher_name": session.get(Teacher, trial.teacher_id).name,
            "same_day": trial.date == clock.today(),
        },
    )


def cancel_trials_ahead(
    session: Session, first: date, last: date, teacher_id: uuid.UUID | None = None
) -> int:
    """Cancel the trials of these days that have not started, of one teacher or of all."""
    query = (
        select(Trial)
        .where(Trial.cancelled.is_(False), Trial.date >= first, Trial.date <= last)
        .order_by(Trial.date, Trial.starts_at, Trial.id)
    )
    if teacher_id is not None:
        query = query.where(Trial.teacher_id == teacher_id)
    ahead = [
        t for t in session.scalars(query) if starts_at(t.date, t.starts_at) > clock.now()
    ]
    for trial in ahead:
        cancel_trial(session, trial)
    return len(ahead)


def open_offer(session: Session, application_id: uuid.UUID) -> Offer | None:
    return session.scalar(
        select(Offer).where(Offer.application_id == application_id, Offer.status == "open")
    )


def withdraw(session: Session, offer: Offer) -> None:
    """Free the slot; the application goes back to where the offer found it."""
    offer.status = "withdrawn"
    application = session.get(Application, offer.application_id)
    application.status = "waiting" if offer.was_waiting else "new"
    session.flush()


def close(session: Session, application: Application) -> None:
    application.status = "closed"
    cancel_future_trials(session, application.id)
    session.flush()


# --- what screens show -------------------------------------------------------------------


def course_brief(course: Course | None) -> dict | None:
    if course is None:
        return None
    return {
        "id": str(course.id),
        "kind": course.kind,
        "instrument": course.instrument,
        "minutes": course.minutes,
        "name_cs": course.name_cs,
        "name_en": course.name_en,
    }


def course_name(course: Course | None, instrument: str | None, language: str) -> str:
    """In the family's language; the instrument's name when there is no course."""
    if course is not None:
        return course.name_en if language == "en" else course.name_cs
    return rules.INSTRUMENT_NAMES[instrument][language]


def place_row(session: Session, teacher_id: uuid.UUID, room_id: uuid.UUID) -> dict:
    room = session.get(Room, room_id)
    return {
        "teacher_id": str(teacher_id),
        "teacher_name": session.get(Teacher, teacher_id).name,
        "room_id": str(room_id),
        "room": room.name,
        "building": session.get(Building, room.building_id).name,
    }


def trial_row(session: Session, trial: Trial) -> dict:
    return {
        "id": str(trial.id),
        "date": trial.date,
        "start": _hhmm(trial.starts_at),
        "minutes": trial.minutes,
        **place_row(session, trial.teacher_id, trial.room_id),
    }


def weekly_row(session: Session, row: Offer | Enrolment) -> dict:
    """An offer or an enrolment."""
    return {
        "id": str(row.id),
        "status": row.status,
        "course": course_brief(session.get(Course, row.course_id)),
        "group_id": str(row.group_id) if row.group_id else None,
        "weekday": row.weekday,
        "start": _hhmm(row.starts_at),
        "minutes": row.minutes,
        "start_date": row.start_date,
        **place_row(session, row.teacher_id, row.room_id),
    }


def _latest(session: Session, model, application_ids: list[uuid.UUID], *where) -> dict:
    rows = session.scalars(
        select(model)
        .where(model.application_id.in_(application_ids), *where)
        .order_by(model.created_at)
    )
    return {row.application_id: row for row in rows}


def _enrolments_in_force(session: Session, application_ids: list[uuid.UUID]) -> dict:
    """Of each application, the enrolment of the latest term already started, else of the
    earliest to come: a confirmed next-term place does not hide the current one."""
    rows = session.execute(
        select(Enrolment, Term.starts_on)
        .join(Term, Term.id == Enrolment.term_id)
        .where(Enrolment.application_id.in_(application_ids))
        .order_by(Term.starts_on, Enrolment.created_at)
    )
    today = clock.today()
    found, terms = {}, {}
    for enrolment, starts in rows:
        key = enrolment.application_id
        if starts <= today or terms.setdefault(key, starts) == starts:
            found[key], terms[key] = enrolment, starts
    return found


def _enrolment_row(session: Session, enrolment: Enrolment) -> dict:
    """`changing`: another weekly time applied before the one shown, and still does, so
    the one shown is not the time since the start date."""
    past, _ = timetable.history_of(session, enrolment)
    since = max(clock.today(), enrolment.start_date)
    return {**weekly_row(session, enrolment), "changing": any(u > since for u, _ in past)}


def application_rows(session: Session, applications: Sequence[Application]) -> list[dict]:
    """With family, student, the current trial, the latest offer and the enrolment in
    force."""
    ids = [a.id for a in applications]
    students = {
        s.id: s
        for s in session.scalars(
            select(Student).where(Student.id.in_([a.student_id for a in applications]))
        )
    }
    families = {
        f.id: f
        for f in session.scalars(
            select(Family).where(Family.id.in_([s.family_id for s in students.values()]))
        )
    }
    trials = _latest(session, Trial, ids, Trial.cancelled.is_(False))
    offers = _latest(session, Offer, ids)
    enrolments = _enrolments_in_force(session, ids)
    rows = []
    for application in applications:
        student = students[application.student_id]
        trial, offer = trials.get(application.id), offers.get(application.id)
        enrolment = enrolments.get(application.id)
        course = session.get(Course, application.course_id) if application.course_id else None
        rows.append(
            {
                "id": str(application.id),
                "status": application.status,
                "created_at": application.created_at,
                "family": family_row(families[student.family_id]),
                "student": student_row(student),
                "instrument": application.instrument,
                "course": course_brief(course),
                "minutes": application.minutes,
                "days": application.days,
                "times": application.times,
                "experience": application.experience,
                "trial": trial_row(session, trial) if trial else None,
                "offer": weekly_row(session, offer) if offer else None,
                "enrolment": _enrolment_row(session, enrolment) if enrolment else None,
            }
        )
    return rows


def applications_of(session: Session, family_id: uuid.UUID) -> list[Application]:
    return list(
        session.scalars(
            select(Application)
            .join(Student, Student.id == Application.student_id)
            .where(Student.family_id == family_id)
            .order_by(Application.created_at, Application.id)
        )
    )


def family_detail(session: Session, family: Family) -> dict:
    from . import placement  # it builds on this module

    return {
        "family": family_row(family),
        "students": [student_row(s) for s in students_of(session, family.id)],
        "applications": application_rows(session, applications_of(session, family.id)),
        "enrolments": placement.current_places(session, family),
    }


def seats_taken(
    session: Session,
    group_id: uuid.UUID,
    ignore_confirmation: uuid.UUID | None = None,
    on: date | None = None,
) -> int:
    """Open offers, active enrolments and places held for re-enrolment of a class group;
    with `on`, without the members whose lessons have ended by that day."""
    offers = session.scalars(
        select(Offer.id).where(Offer.group_id == group_id, Offer.status == "open")
    ).all()
    members = select(Enrolment.id).where(
        Enrolment.group_id == group_id, Enrolment.status == "active"
    )
    if on is not None:
        members = members.where(Enrolment.end_date.is_(None) | (Enrolment.end_date > on))
    enrolments = session.scalars(members).all()
    pending = session.scalars(
        select(Confirmation.id)
        .join(ReenrolmentRound, ReenrolmentRound.term_id == Confirmation.term_id)
        .where(
            Confirmation.group_id == group_id,
            Confirmation.status == "pending",
            ReenrolmentRound.deadline >= clock.today(),
        )
    ).all()
    held = [one for one in pending if one != ignore_confirmation]
    return len(offers) + len(enrolments) + len(held)


def group_row(session: Session, group: ClassGroup, years: dict[uuid.UUID, str]) -> dict:
    course = session.get(Course, group.course_id)
    term = session.get(Term, group.term_id)
    taken = seats_taken(session, group.id)
    ahead = [
        until for until, _ in timetable.past_slots(session, group_id=group.id)
        if until > clock.today()
    ]
    return {
        "id": str(group.id),
        "course": course_brief(course),
        "term": {
            "id": str(term.id),
            "number": term.number,
            "year_name": years[term.year_id],
            "start": term.starts_on,
            "end": term.ends_on,
        },
        "weekday": group.weekday,
        "start": _hhmm(group.starts_at),
        "minutes": group.minutes,
        **place_row(session, group.teacher_id, group.room_id),
        "size_limit": course.size_limit,
        "taken": taken,
        # The day from which the time shown applies, while that is still ahead.
        "from": max(ahead) if ahead else None,
        "free": None if course.size_limit is None else max(course.size_limit - taken, 0),
    }
