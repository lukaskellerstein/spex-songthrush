"""Apply, try a lesson, get a place or wait for one."""

from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from common import clock
from common.auth import Principal, require
from common.events import publish
from common.service import get_session
from common.web import fail, found, row
from school import families, notify, timetable
from school.models import (
    Application,
    Closure,
    Course,
    Family,
    FreedPlace,
    Lesson,
    LessonStudent,
    Parent,
    Place,
    Room,
    Slot,
    Student,
    Teacher,
    Term,
)
from school.times import TimeOfDay
from school.timetable_api import AFTER_PLACE_ENDS, PlaceIn, make_place, slot_out, unpaid_for
from school.views import student_name

router = APIRouter()
office = require("director", "office")
parent_only = require("parent")
Day = date  # for a field that is itself called date


class Apply(BaseModel):
    parent_name: str = Field(min_length=1)
    email: str = Field(pattern=r"^\s*[^@\s]+@[^@\s]+\s*$")
    phone: str = Field(min_length=3)
    language: Literal["cs", "en"] = "cs"
    first_name: str = Field(min_length=1)
    last_name: str = Field(min_length=1)
    birth_date: date
    course_id: str
    minutes: int | None = None
    preferred: str = Field(default="", max_length=2000)
    plays: str = Field(default="", max_length=2000)
    privacy: bool = False


@router.get("/public/courses")
def public_courses(session: Session = Depends(get_session)) -> list[dict[str, Any]]:
    keys = ("id", "kind", "name_cs", "name_en", "min_age", "max_age")
    query = select(Course).order_by(Course.kind.desc(), Course.name_cs)
    return [{k: getattr(c, k) for k in keys} for c in session.scalars(query)]


def join_family(
    session: Session, *, email: str, parent_name: str, phone: str,
    language: Literal["cs", "en"] | str, child: families.StudentIn,
) -> tuple[Family, Student, bool]:
    """The family with this address, or a new one, and the child in it."""
    parent = session.scalar(select(Parent).where(Parent.email == email))
    if parent is None:
        family = families.save_family(
            session,
            Family(),
            families.FamilyIn.model_validate({
                "name": child.last_name,
                "language": language,
                "parents": [{"name": parent_name, "email": email, "phone": phone}],
                "students": [child.model_dump()],
            }),
        )
        session.flush()
        return family, families.students_of(session, family.id)[0], True
    # A known address: add the child, but change nothing the family has.
    family = found(session, Family, parent.family_id)
    same = [
        s for s in families.students_of(session, family.id)
        if (s.first_name, s.last_name, s.birth_date)
        == (child.first_name, child.last_name, child.birth_date)
    ]
    student = same[0] if same else Student(family_id=family.id, **child.model_dump(
        exclude={"id"}))
    session.add(student)
    families.announce(session, family)
    return family, student, False


@router.post("/public/apply", status_code=201)
def apply(body: Apply, session: Session = Depends(get_session)) -> dict[str, str]:
    if not body.privacy:
        raise fail("privacy_not_acknowledged")
    course = found(session, Course, body.course_id)
    if course.kind == "individual" and body.minutes not in (30, 45, 60):
        raise fail("unknown_length")
    email = body.email.strip().lower()
    child = families.StudentIn(
        first_name=body.first_name, last_name=body.last_name, birth_date=body.birth_date
    )
    family, student, _ = join_family(
        session, email=email, parent_name=body.parent_name, phone=body.phone,
        language=body.language, child=child,
    )
    now = clock.now()
    session.add(
        Application(
            family_id=family.id,
            student_id=student.id,
            course_id=course.id,
            minutes=body.minutes if course.kind == "individual" else course.minutes,
            preferred=body.preferred,
            plays=body.plays,
            created_at=now,
            privacy_ack_at=now,
        )
    )
    # Identity sends the sign-in link; it gets the family first.
    publish(session, "parent.invite", {"email": email})
    session.commit()
    return {"status": "received"}


def application_out(session: Session, item: Application) -> dict[str, Any]:
    student = found(session, Student, item.student_id)
    course = found(session, Course, item.course_id)
    out = {
        **row(item),
        "created_at": item.created_at.isoformat(),
        "privacy_ack_at": item.privacy_ack_at.isoformat(),
        "student": student_name(student),
        "birth_date": str(student.birth_date),
        "course_cs": course.name_cs,
        "course_en": course.name_en,
        "course_kind": course.kind,
        "offer": None,
        "trial": None,
    }
    place = session.get(Place, item.place_id) if item.place_id else None
    if place:
        slot = found(session, Slot, place.slot_id)
        offer = slot_out(session, slot)
        del offer["places"]
        out["offer"] = {**offer, "start_date": str(place.start_date)}
    trial = session.get(Lesson, item.trial_lesson_id) if item.trial_lesson_id else None
    if trial:
        out["trial"] = {
            "date": str(trial.date),
            "start": f"{trial.start // 60:02d}:{trial.start % 60:02d}",
            "teacher": found(session, Teacher, trial.teacher_id).name,
            "room": found(session, Room, trial.room_id).name,
        }
    return out


def by_arrival(session: Session, *where: Any) -> list[Application]:
    query = select(Application).where(*where).order_by(Application.created_at, Application.id)
    return list(session.scalars(query))


@router.get("/applications", dependencies=[Depends(office)])
def applications(session: Session = Depends(get_session)) -> list[dict[str, Any]]:
    open_ = by_arrival(session, Application.status.in_(["waiting", "offered"]))
    return [application_out(session, a) for a in open_]


@router.get("/waiting-list", dependencies=[Depends(office)])
def waiting_list(session: Session = Depends(get_session)) -> list[dict[str, Any]]:
    """One list for each instrument or group, first come first."""
    result = []
    for course in session.scalars(select(Course).order_by(Course.name_cs)):
        waiting = by_arrival(
            session, Application.course_id == course.id, Application.status == "waiting"
        )
        if waiting:
            result.append(
                {
                    "course_id": course.id,
                    "course_cs": course.name_cs,
                    "applications": [application_out(session, a) for a in waiting],
                }
            )
    return result


def note_freed(session: Session, course_id: str, slot_id: str | None) -> None:
    if by_arrival(session, Application.course_id == course_id, Application.status == "waiting"):
        session.add(FreedPlace(course_id=course_id, slot_id=slot_id, at=clock.now()))
        session.flush()


def place_ended(session: Session, place: Place) -> None:
    slot = found(session, Slot, place.slot_id)
    note_freed(session, slot.course_id, slot.id)


AFTER_PLACE_ENDS.append(place_ended)


@router.get("/freed", dependencies=[Depends(office)])
def freed(session: Session = Depends(get_session)) -> list[dict[str, Any]]:
    result = []
    query = select(FreedPlace).where(FreedPlace.done.is_(False)).order_by(FreedPlace.at)
    for item in session.scalars(query):
        waiting = by_arrival(
            session, Application.course_id == item.course_id, Application.status == "waiting"
        )
        if waiting:
            result.append(
                {
                    "id": item.id,
                    "course_cs": found(session, Course, item.course_id).name_cs,
                    "at": item.at.isoformat(),
                    "first": application_out(session, waiting[0]),
                }
            )
    return result


@router.post("/freed/{freed_id}/done", status_code=204, dependencies=[Depends(office)])
def freed_done(freed_id: str, session: Session = Depends(get_session)) -> None:
    found(session, FreedPlace, freed_id).done = True
    session.commit()


class TrialIn(BaseModel):
    # An existing lesson of a group, or the details of a one-off lesson.
    lesson_id: str | None = None
    teacher_id: str | None = None
    room_id: str | None = None
    date: Day | None = None
    start: TimeOfDay | None = None
    minutes: int = 30


def open_application(session: Session, application_id: str, *states: str) -> Application:
    item = found(session, Application, application_id)
    if item.status not in states:
        raise fail("wrong_state")
    return item


def term_of(session: Session, day: date) -> Term:
    term = session.scalar(select(Term).where(Term.start <= day, Term.end >= day))
    if term is None:
        raise fail("outside_terms")
    if session.scalar(
        select(Closure.id).where(
            Closure.year_id == term.year_id, Closure.start <= day, Closure.end >= day
        )
    ):
        raise fail("school_closed")
    return term


def drop_trial(session: Session, item: Application) -> None:
    lesson = session.get(Lesson, item.trial_lesson_id) if item.trial_lesson_id else None
    if lesson and lesson.date >= clock.today():
        if lesson.kind == "trial":
            timetable.remove_lesson(session, lesson)
        else:
            entry = session.scalar(
                select(LessonStudent).where(
                    LessonStudent.lesson_id == lesson.id,
                    LessonStudent.student_id == item.student_id,
                    LessonStudent.place_id.is_(None),
                )
            )
            if entry:
                session.delete(entry)
        item.trial_lesson_id = None


@router.post("/applications/{application_id}/trial", dependencies=[Depends(office)])
def invite_trial(
    application_id: str, body: TrialIn, session: Session = Depends(get_session)
) -> dict[str, Any]:
    item = open_application(session, application_id, "waiting")
    drop_trial(session, item)
    if body.lesson_id:
        lesson = found(session, Lesson, body.lesson_id)
        if lesson.course_id != item.course_id or lesson.status != "planned":
            raise fail("wrong_lesson")
        timetable.check_clashes(
            session, [lesson.date], lesson.start, lesson.minutes, None, None,
            [item.student_id], ignore=[lesson.id],
        )
    else:
        if None in (body.teacher_id, body.room_id, body.date, body.start):
            raise fail("missing_time")
        assert body.date and body.teacher_id and body.room_id and body.start is not None
        term = term_of(session, body.date)
        course = found(session, Course, item.course_id)
        room = found(session, Room, body.room_id)
        timetable.check_room(session, course, body.teacher_id, room)
        timetable.check_hours(
            session, body.teacher_id, room, body.date.weekday(), body.start, body.minutes
        )
        timetable.check_clashes(
            session, [body.date], body.start, body.minutes, body.teacher_id, body.room_id,
            [item.student_id],
        )
        lesson = Lesson(
            term_id=term.id, course_id=course.id, teacher_id=body.teacher_id,
            room_id=body.room_id, date=body.date, start=body.start, minutes=body.minutes,
            kind="trial",
        )
        session.add(lesson)
        session.flush()
    session.add(LessonStudent(lesson_id=lesson.id, student_id=item.student_id))
    item.trial_lesson_id = lesson.id
    session.commit()
    return application_out(session, item)


@router.post("/applications/{application_id}/offer", dependencies=[Depends(office)])
def offer(
    application_id: str, body: PlaceIn, session: Session = Depends(get_session)
) -> dict[str, Any]:
    """The offered time is held, so nobody else can be given it."""
    item = open_application(session, application_id, "waiting")
    if body.student_id != item.student_id:
        raise fail("wrong_student")
    place = make_place(session, body, status="held")
    slot = found(session, Slot, place.slot_id)
    if slot.course_id != item.course_id:
        raise fail("wrong_course")
    item.status, item.place_id = "offered", place.id
    course = found(session, Course, slot.course_id)
    notify.family(
        session,
        item.family_id,
        "offer",
        {
            "student": student_name(found(session, Student, item.student_id)),
            "course_cs": course.name_cs,
            "course_en": course.name_en,
            "teacher": found(session, Teacher, slot.teacher_id).name,
            "weekday": slot.weekday,
            "time": f"{slot.start // 60:02d}:{slot.start % 60:02d}",
            "start_date": str(place.start_date),
        },
    )
    session.commit()
    return application_out(session, item)


def end_offer(session: Session, item: Application, status: str) -> None:
    place = session.get(Place, item.place_id) if item.place_id else None
    item.status, item.place_id = status, None
    session.flush()
    if place and place.status == "held":
        slot_id = place.slot_id
        timetable.release_held(session, place)
        note_freed(session, item.course_id, slot_id)


@router.post("/applications/{application_id}/withdraw", dependencies=[Depends(office)])
def withdraw(application_id: str, session: Session = Depends(get_session)) -> dict[str, Any]:
    item = open_application(session, application_id, "waiting", "offered")
    drop_trial(session, item)
    end_offer(session, item, "withdrawn")
    session.commit()
    return application_out(session, item)


@router.get("/my/applications")
def my_applications(
    principal: Principal = Depends(parent_only), session: Session = Depends(get_session)
) -> list[dict[str, Any]]:
    mine = families.own_family(session, principal)
    return [application_out(session, a)
            for a in by_arrival(session, Application.family_id == mine.id)]


class Answer(BaseModel):
    accept: bool


@router.post("/my/applications/{application_id}/answer")
def answer(
    application_id: str,
    body: Answer,
    principal: Principal = Depends(parent_only),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    item = found(session, Application, application_id)
    if item.family_id != families.own_family(session, principal).id:
        raise fail("not_found", 404)
    if item.status != "offered" or item.place_id is None:
        raise fail("wrong_state")
    if body.accept:
        place = found(session, Place, item.place_id)
        term = found(session, Term, found(session, Slot, place.slot_id).term_id)
        if unpaid_for(session, found(session, Student, item.student_id), term):
            raise fail("unpaid_no_place")
        timetable.activate(session, place)
        item.status = "accepted"
    else:
        end_offer(session, item, "declined")
    session.commit()
    return application_out(session, item)
