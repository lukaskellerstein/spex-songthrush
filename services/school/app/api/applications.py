"""Office: trial, offer, waiting list. Parent: follow, accept, decline (FR-012, FR-015)."""

import uuid
from datetime import date, time
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import applications, holds, timetable
from app.db.models import (
    Application,
    Course,
    Enrolment,
    Group,
    Lesson,
    Participant,
    Student,
    Teacher,
    Term,
    shared,
)
from app.domain import timetable as rules
from common import clock, events
from common.api import Tx, get_or_404, row
from common.auth import Identity, require
from common.web import ApiError, conflict, not_found

router = APIRouter()
office = require("office")
parent = require("parent")


class TrialIn(BaseModel):
    """A visit to a group lesson, or a free lesson of its own."""

    lesson_id: uuid.UUID | None = None
    teacher_id: uuid.UUID | None = None
    room_id: uuid.UUID | None = None
    day: date | None = None
    start: time | None = None


class OfferIn(BaseModel):
    group_id: uuid.UUID | None = None
    term_id: uuid.UUID | None = None
    teacher_id: uuid.UUID | None = None
    room_id: uuid.UUID | None = None
    weekday: int | None = Field(None, ge=0, le=6)
    start: time | None = None
    starts_on: date | None = None


def describe(session: Session, application: Application) -> dict[str, Any]:
    course = session.get(Course, application.course_id)
    assert course
    offer = None
    if application.enrolment_id and application.state in ("offered", "accepted"):
        enrolment = session.get(Enrolment, application.enrolment_id)
        assert enrolment
        when: Any = session.get(Group, enrolment.group_id) if enrolment.group_id else enrolment
        teacher = session.get(Teacher, when.teacher_id)
        assert teacher
        offer = {
            "weekday": when.weekday,
            "start": when.start,
            "teacher": teacher.name,
            "starts_on": enrolment.starts_on,
        }
    trial = (
        session.get(Lesson, application.trial_lesson_id) if application.trial_lesson_id else None
    )
    return row(application) | {
        "course_cs": course.name_cs,
        "course_en": course.name_en,
        "course_kind": course.kind,
        "offer": offer,
        "trial": {"day": trial.day, "start": trial.start} if trial else None,
    }


def end_trial(session: Session, application: Application) -> None:
    """A trial still ahead is given up when the application moves on or closes."""
    lesson = (
        session.get(Lesson, application.trial_lesson_id) if application.trial_lesson_id else None
    )
    if lesson is None or lesson.starts_at <= clock.now():
        return
    application.trial_lesson_id = None
    session.flush()
    for participant in session.scalars(
        select(Participant).where(
            Participant.lesson_id == lesson.id, Participant.student_id == application.student_id
        )
    ):
        session.delete(participant)
    if lesson.kind == "trial":
        session.flush()
        session.delete(lesson)
    session.flush()


@router.get("/applications")
def listing(session: Tx, _: Identity = Depends(office)) -> list[dict[str, Any]]:
    query = (
        select(Application)
        .where(Application.state != "unconfirmed")
        .order_by(Application.submitted_at)
    )
    return [describe(session, a) for a in session.scalars(query)]


@router.get("/waiting-lists")
def waiting_lists(session: Tx, _: Identity = Depends(office)) -> list[dict]:
    return applications.waiting_lists(session)


@router.post("/applications/{ident}/wait")
def wait(ident: uuid.UUID, session: Tx, _: Identity = Depends(office)) -> dict[str, Any]:
    application = get_or_404(session, Application, ident)
    applications.move_to(application, "waiting")
    return describe(session, application)


@router.post("/applications/{ident}/trial")
def trial(
    ident: uuid.UUID, body: TrialIn, session: Tx, _: Identity = Depends(office)
) -> dict[str, Any]:
    application = get_or_404(session, Application, ident)
    course = session.get(Course, application.course_id)
    student = session.get(Student, application.student_id)
    assert course and student
    applications.move_to(application, "trial_booked")
    timetable.lock(session)
    if body.lesson_id:
        lesson = get_or_404(session, Lesson, body.lesson_id)
        group = session.get(Group, lesson.group_id) if lesson.group_id else None
        if group is None or lesson.state != "planned" or lesson.starts_at <= clock.now():
            raise conflict("cannot_trial_there")
        term = session.get(Term, group.term_id)
        assert term
        timetable.refuse(
            rules.group_rule(
                timetable.places_taken(session, group.id),
                group.size_limit,
                student.birth_date,
                group.min_age,
                group.max_age,
                term.first_day,
            )
        )
        others = timetable.bookings(session, [lesson.day], ignore=[lesson.id])
        own = [b for b in others if student.id in b.students]
        new = rules.Booking(
            lesson.day, lesson.start, lesson.minutes, None, None, None, frozenset([student.id])
        )
        timetable.refuse(rules.clash(new, own))
    else:
        if not (body.teacher_id and body.room_id and body.day and body.start):
            raise ApiError(400, "invalid_input", fields=["teacher_id", "room_id", "day", "start"])
        term = session.scalar(
            select(Term).where(Term.first_day <= body.day, Term.last_day >= body.day)
        )
        if term is None:
            raise conflict("outside_term")
        if timetable.interval(body.day, body.start, course.minutes)[0] <= clock.now():
            raise conflict("in_the_past")
        slot = timetable.Slot(body.teacher_id, body.room_id, body.start)
        timetable.check(session, course, slot, [body.day], students=[student.id])
        lesson = timetable.new_lesson(
            session, term_id=term.id, course=course, slot=slot, day=body.day, kind="trial"
        )
    timetable.add_participant(session, lesson, student.id, None)
    application.trial_lesson_id = lesson.id
    return describe(session, application)


@router.post("/applications/{ident}/offer")
def offer(
    ident: uuid.UUID, body: OfferIn, session: Tx, _: Identity = Depends(office)
) -> dict[str, Any]:
    """The offered place holds its time until answered or withdrawn."""
    application = get_or_404(session, Application, ident)
    course = session.get(Course, application.course_id)
    student = session.get(Student, application.student_id)
    assert course and student
    applications.move_to(application, "offered")
    end_trial(session, application)
    group = get_or_404(session, Group, body.group_id) if body.group_id else None
    if group:
        if group.course_id != course.id:
            raise conflict("group_of_another_course")
        term = session.get(Term, group.term_id)
    else:
        if not (body.term_id and body.teacher_id and body.room_id and body.start) or (
            body.weekday is None
        ):
            raise ApiError(400, "invalid_input", fields=["term_id", "teacher_id", "room_id"])
        term = get_or_404(session, Term, body.term_id)
    assert term
    holds.refuse_new_place(session, student.family_id, term)
    # A child joining during the term starts now and pays for what is left (FR-015).
    starts_on = body.starts_on or max(term.first_day, clock.today())
    if group:
        enrolment = timetable.enrol_group(
            session, student=student, group=group, starts_on=starts_on, state="offered"
        )
    else:
        assert body.teacher_id and body.room_id and body.start and body.weekday is not None
        enrolment = timetable.enrol_individual(
            session,
            student=student,
            course=course,
            term=term,
            slot=timetable.Slot(body.teacher_id, body.room_id, body.start),
            weekday=body.weekday,
            starts_on=starts_on,
            state="offered",
        )
    application.enrolment_id = enrolment.id
    described = describe(session, application)
    events.publish(
        session,
        shared,
        "place_offered",
        {
            "application_id": application.id,
            "family_id": application.family_id,
            "child": student.name,
            "course_cs": course.name_cs,
            "course_en": course.name_en,
            "weekday": described["offer"]["weekday"],
            "start": described["offer"]["start"].strftime("%H:%M"),
            "teacher": described["offer"]["teacher"],
        },
    )
    return described


def give_up_offer(session: Session, application: Application, state: str) -> dict[str, Any]:
    """Frees the offered time and says who is now first in the matching waiting list."""
    enrolment = (
        session.get(Enrolment, application.enrolment_id) if application.enrolment_id else None
    )
    applications.move_to(application, state)
    if enrolment and enrolment.state == "offered":
        timetable.release(session, enrolment, "lapsed")
    session.flush()
    course = session.get(Course, application.course_id)
    assert course
    key = str(course.id) if course.kind == "group" else course.instrument
    first = next(
        (
            entry
            for found in applications.waiting_lists(session)
            if found["key"] == key
            for entry in found["applications"]
            if entry["id"] != application.id
        ),
        None,
    )
    return describe(session, application) | {"first_waiting": first}


@router.post("/applications/{ident}/withdraw-offer")
def withdraw_offer(ident: uuid.UUID, session: Tx, _: Identity = Depends(office)) -> dict[str, Any]:
    application = get_or_404(session, Application, ident)
    if application.state != "offered":
        raise conflict("wrong_state", state=application.state)
    return give_up_offer(session, application, "waiting")


@router.post("/applications/{ident}/withdraw")
def withdraw(ident: uuid.UUID, session: Tx, _: Identity = Depends(office)) -> dict[str, Any]:
    application = get_or_404(session, Application, ident)
    end_trial(session, application)
    return give_up_offer(session, application, "withdrawn")


def own(session: Session, ident: uuid.UUID, identity: Identity) -> Application:
    application = get_or_404(session, Application, ident)
    if str(application.family_id) != identity.family_id:
        raise not_found()
    if application.state != "offered":
        raise conflict("wrong_state", state=application.state)
    return application


@router.get("/my/applications")
def mine(session: Tx, identity: Identity = Depends(parent)) -> list[dict[str, Any]]:
    query = (
        select(Application)
        .where(Application.family_id == uuid.UUID(identity.family_id))
        .order_by(Application.submitted_at)
    )
    return [describe(session, a) for a in session.scalars(query)]


@router.post("/offers/{ident}/accept")
def accept(ident: uuid.UUID, session: Tx, identity: Identity = Depends(parent)) -> dict[str, Any]:
    application = own(session, ident, identity)
    enrolment = session.get(Enrolment, application.enrolment_id)
    student = session.get(Student, application.student_id)
    assert enrolment and student
    term = session.get(Term, enrolment.term_id)
    assert term
    holds.refuse_new_place(session, student.family_id, term)
    applications.move_to(application, "accepted")
    timetable.start_from(session, enrolment, clock.today())
    enrolment.state = "active"
    timetable.publish_enrolment(session, enrolment)
    return describe(session, application)


@router.post("/offers/{ident}/decline")
def decline(ident: uuid.UUID, session: Tx, identity: Identity = Depends(parent)) -> dict[str, Any]:
    answer = give_up_offer(session, own(session, ident, identity), "declined")
    answer.pop("first_waiting")
    return answer
