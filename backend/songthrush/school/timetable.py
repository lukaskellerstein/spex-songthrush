"""The timetable: the office plans it; teachers and parents see their own."""

from datetime import date
from datetime import date as Day
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from songthrush.common import auth, clock
from songthrush.common.db import get_db
from songthrush.common.fields import Clock
from songthrush.school import planning
from songthrush.school.models import (
    Building,
    Family,
    GroupCourse,
    Instrument,
    Lesson,
    LessonStudent,
    Place,
    Room,
    SchoolYear,
    Staff,
    Student,
    WeeklyLesson,
)

router = APIRouter(prefix="/api/school")
office = APIRouter(prefix="/timetable", dependencies=[Depends(auth.require("office"))])
mine = APIRouter(prefix="/my")


class PlaceData(BaseModel):
    student_id: int
    # None: as before; a new student starts with the term, or today if the lesson is old.
    starts_on: date | None = None


class Slot(BaseModel):
    year: int
    term: Literal[1, 2]
    weekday: int = Field(ge=0, le=6)  # 0 is Monday
    start: Clock
    teacher_id: str
    room_id: int
    instrument_id: int | None = None  # an individual lesson ...
    length_minutes: int | None = None  # ... of this length
    group_id: int | None = None  # or a group meeting


class WeeklyData(Slot):
    students: list[PlaceData] = []


class PlaceView(BaseModel):
    student_id: int
    starts_on: date


class WeeklyView(Slot):
    id: int
    end: str
    students: list[PlaceView]


class DatedView(BaseModel):
    id: int
    date: Day
    start: str
    end: str
    teacher_id: str
    room_id: int
    status: str
    students: list[int]


class Where(BaseModel):
    course: str
    building: str
    room: str


class ClassView(Where):
    id: int
    year: int
    term: int
    weekday: int
    start: str
    end: str
    students: list[str]


class Contact(BaseModel):
    id: int
    name: str
    parent_name: str
    phone: str
    email: str


class Classes(BaseModel):
    lessons: list[ClassView]
    students: list[Contact]


class ChildLesson(Where):
    id: int
    date: Day
    start: str
    end: str
    teacher: str
    status: str
    mark: str | None
    moved_from: Day | None
    can_excuse: bool


class LessonNote(BaseModel):
    id: int
    date: Day
    course: str
    teacher: str
    mark: str | None
    note: str


class Child(BaseModel):
    student_id: int
    name: str
    lessons: list[ChildLesson]
    notes: list[LessonNote]  # the newest first


def _view(db: Session, weekly: WeeklyLesson) -> WeeklyView:
    length = None
    if weekly.instrument_id is not None:
        length = planning.minutes(weekly.end) - planning.minutes(weekly.start)
    return WeeklyView(
        id=weekly.id,
        year=weekly.year,
        term=1 if weekly.term == 1 else 2,
        weekday=weekly.weekday,
        start=weekly.start,
        end=weekly.end,
        teacher_id=weekly.teacher_id,
        room_id=weekly.room_id,
        instrument_id=weekly.instrument_id,
        length_minutes=length,
        group_id=weekly.group_id,
        students=[
            PlaceView(student_id=p.student_id, starts_on=p.starts_on)
            for p in planning.places_of(db, weekly.id)
        ],
    )


def save(db: Session, weekly: WeeklyLesson, body: WeeklyData, held: bool = False) -> None:
    """Plan a new or changed weekly lesson and its dated lessons. Callers commit.

    `held`: the time was kept for the student, so a concert since then does not refuse it.
    """
    # Imported here: concerts use the attendance rules, which use this module.
    from songthrush.school import concerts

    new = weekly.id is None
    slot = ("weekday", "start", "teacher_id", "room_id")
    kept = not new and all(getattr(weekly, key) == getattr(body, key) for key in slot)
    year = planning.lock_year(db, body.year)
    if year is None or (not new and (weekly.year, weekly.term) != (body.year, body.term)):
        raise HTTPException(422, "invalid")
    first, last = planning.term_span(year, body.term)
    since = planning.today()
    if new and body.instrument_id is not None and body.students:
        # A new individual lesson has no dates before its student starts.
        since = max(since, body.students[0].starts_on or first)
    taken = 0 if new else len(planning.places_of(db, weekly.id))
    for key in ("year", "term", "weekday", "start", "teacher_id", "room_id"):
        setattr(weekly, key, getattr(body, key))
    weekly.instrument_id, weekly.group_id = body.instrument_id, body.group_id
    ids = [p.student_id for p in body.students]
    planning.check(db, weekly, ids, body.length_minutes, since=since, concerts=not (held or kept))
    db.add(weekly)
    db.flush()

    default = first if new else min(max(first, planning.today()), last)
    present = {p.student_id: p for p in planning.places_of(db, weekly.id)}
    for data in body.students:
        place = present.pop(data.student_id, None)
        if place is None:
            place = Place(weekly_id=weekly.id, student_id=data.student_id, starts_on=default)
            db.add(place)
        if data.starts_on is not None:
            if data.starts_on > last:
                raise HTTPException(422, "invalid")
            place.starts_on = max(data.starts_on, first)
    for place in present.values():
        db.delete(place)
    touched = set(ids) | set(present)
    if len(body.students) < taken:
        planning.free(db, weekly)
    planning.sync(db, weekly, since=None if new else planning.today())
    concerts.cancel_clashing(db)
    _tell_billing(db, touched)


def _tell_billing(db: Session, student_ids: set[int]) -> None:
    """A new charge is invoiced at once."""
    # Imported here: the billing news uses the make-up rules, which use this module.
    from songthrush.school import billing_feed

    db.flush()
    billing_feed.tell(db, billing_feed.families_of(db, student_ids))


def join(db: Session, slot: WeeklyLesson, student_id: int, starts_on: date) -> None:
    """Put the student into this weekly time: into the group that meets then, or into a
    new weekly lesson. Callers commit."""
    meeting = planning.meeting_like(db, slot)
    students = []
    if meeting is not None:
        students = [
            PlaceData(student_id=p.student_id)
            for p in planning.places_of(db, meeting.id)
            if p.student_id != student_id  # the office may have added them by hand
        ]
    students.append(PlaceData(student_id=student_id, starts_on=starts_on))
    individual = slot.instrument_id is not None
    length = planning.minutes(slot.end) - planning.minutes(slot.start)
    data = WeeklyData(
        year=slot.year,
        term=1 if slot.term == 1 else 2,
        weekday=slot.weekday,
        start=slot.start,
        teacher_id=slot.teacher_id,
        room_id=slot.room_id,
        instrument_id=slot.instrument_id,
        length_minutes=length if individual else None,
        group_id=slot.group_id,
        students=students,
    )
    save(db, meeting or WeeklyLesson(), data, held=True)


def own_place(db: Session, place_id: int, account_id: str) -> bool:
    """The place belongs to a child of this parent account."""
    query = (
        select(Place.id)
        .join(Student, Student.id == Place.student_id)
        .join(Family, Family.id == Student.family_id)
        .where(Place.id == place_id, Family.account_id == account_id)
    )
    return db.scalar(query) is not None


def _weekly(db: Session, weekly_id: int) -> WeeklyLesson:
    weekly = db.get(WeeklyLesson, weekly_id)
    if weekly is None:
        raise HTTPException(404, "not_found")
    return weekly


def _refuse_if_held(db: Session, weekly: WeeklyLesson) -> None:
    """A group time with an offered place, or one to be confirmed, cannot move or go."""
    if planning.holds_on(db, weekly):
        raise HTTPException(409, "offer_held")
    if planning.pending_on(db, weekly):
        raise HTTPException(409, "place_held")


@office.get("")
def list_weekly(year: int, term: int, db: Session = Depends(get_db)) -> list[WeeklyView]:
    query = (
        select(WeeklyLesson)
        .where(WeeklyLesson.year == year, WeeklyLesson.term == term)
        .order_by(WeeklyLesson.weekday, WeeklyLesson.start, WeeklyLesson.id)
    )
    return [_view(db, weekly) for weekly in db.scalars(query)]


@office.post("", status_code=201)
def add_weekly(body: WeeklyData, db: Session = Depends(get_db)) -> WeeklyView:
    weekly = WeeklyLesson()
    save(db, weekly, body)
    db.commit()
    return _view(db, weekly)


@office.put("/{weekly_id}")
def change_weekly(weekly_id: int, body: WeeklyData, db: Session = Depends(get_db)) -> WeeklyView:
    weekly = _weekly(db, weekly_id)
    planning.lock_year(db, weekly.year)
    slot = ("weekday", "start", "teacher_id", "room_id", "group_id")
    if any(getattr(weekly, key) != getattr(body, key) for key in slot):
        _refuse_if_held(db, weekly)
    save(db, weekly, body)
    db.commit()
    return _view(db, weekly)


@office.delete("/{weekly_id}", status_code=204)
def remove_weekly(weekly_id: int, db: Session = Depends(get_db)) -> None:
    weekly = _weekly(db, weekly_id)
    planning.lock_year(db, weekly.year)
    _refuse_if_held(db, weekly)
    students = {place.student_id for place in planning.places_of(db, weekly.id)}
    planning.remove(db, weekly)
    _tell_billing(db, students)
    db.commit()


def _students_of(db: Session, lesson_id: int) -> list[int]:
    query = select(LessonStudent.student_id).where(LessonStudent.lesson_id == lesson_id)
    return list(db.scalars(query.order_by(LessonStudent.student_id)))


@office.get("/{weekly_id}/lessons")
def dated_lessons(weekly_id: int, db: Session = Depends(get_db)) -> list[DatedView]:
    _weekly(db, weekly_id)
    return [
        DatedView(
            id=row.id,
            date=row.date,
            start=row.start,
            end=row.end,
            teacher_id=row.teacher_id,
            room_id=row.room_id,
            status=row.status,
            students=_students_of(db, row.id),
        )
        for row in planning.lessons_of(db, weekly_id)
    ]


def where(db: Session, weekly: WeeklyLesson, room_id: int) -> dict[str, str]:
    course: GroupCourse | Instrument | None
    if weekly.group_id is not None:
        course = db.get(GroupCourse, weekly.group_id)
    else:
        course = db.get(Instrument, weekly.instrument_id)
    room = db.get(Room, room_id)
    assert course is not None and room is not None
    building = db.get(Building, room.building_id)
    assert building is not None
    return {"course": course.name, "building": building.name, "room": room.name}


@mine.get("/classes")
def my_classes(
    principal: auth.Principal = Depends(auth.require("teacher")), db: Session = Depends(get_db)
) -> Classes:
    """A teacher's weekly lessons in the terms that are not over, and their students."""
    today = planning.today()
    years = {y.year: y for y in db.scalars(select(SchoolYear))}
    query = (
        select(WeeklyLesson)
        .where(WeeklyLesson.teacher_id == principal.id)
        .order_by(WeeklyLesson.year, WeeklyLesson.term, WeeklyLesson.weekday, WeeklyLesson.start)
    )
    lessons, contacts = [], {}
    for weekly in db.scalars(query):
        if planning.term_span(years[weekly.year], weekly.term)[1] < today:
            continue
        names = []
        for place in planning.places_of(db, weekly.id):
            student = db.get(Student, place.student_id)
            assert student is not None
            family = db.get(Family, student.family_id)
            assert family is not None
            names.append(student.name)
            contacts[student.id] = Contact(
                id=student.id,
                name=student.name,
                parent_name=family.name,
                phone=family.phone,
                email=family.email,
            )
        lessons.append(
            ClassView(
                id=weekly.id,
                year=weekly.year,
                term=weekly.term,
                weekday=weekly.weekday,
                start=weekly.start,
                end=weekly.end,
                students=names,
                **where(db, weekly, weekly.room_id),
            )
        )
    return Classes(lessons=lessons, students=sorted(contacts.values(), key=lambda c: c.name))


@mine.get("/timetable")
def my_timetable(
    principal: auth.Principal = Depends(auth.require("parent")), db: Session = Depends(get_db)
) -> list[Child]:
    """For each of the parent's children: the coming lessons, from today on, and the
    teachers' notes."""
    students = db.scalars(
        select(Student)
        .join(Family, Family.id == Student.family_id)
        .where(Family.account_id == principal.id)
        .order_by(Student.id)
    )
    children = []
    for student in students:
        query = (
            select(Lesson, WeeklyLesson, LessonStudent, Staff)
            .join(LessonStudent, LessonStudent.lesson_id == Lesson.id)
            .join(WeeklyLesson, WeeklyLesson.id == Lesson.weekly_id)
            .join(Staff, Staff.id == Lesson.teacher_id)
            .where(LessonStudent.student_id == student.id)
            .order_by(Lesson.date, Lesson.start)
        )
        lessons, notes = [], []
        for lesson, weekly, row, teacher in db.execute(query).all():
            coming = lesson.date >= planning.today()
            if not coming and not row.note:
                continue
            place = where(db, weekly, lesson.room_id)
            if row.note:
                notes.append(
                    LessonNote(
                        id=lesson.id,
                        date=lesson.date,
                        course=place["course"],
                        teacher=teacher.name,
                        mark=row.mark,
                        note=row.note,
                    )
                )
            if coming:
                lessons.append(
                    ChildLesson(
                        id=lesson.id,
                        date=lesson.date,
                        start=lesson.start,
                        end=lesson.end,
                        teacher=teacher.name,
                        status=lesson.status,
                        mark=row.mark,
                        moved_from=lesson.moved_from,
                        can_excuse=lesson.status == "planned"
                        and row.mark is None
                        and planning.moment(lesson.date, lesson.start) > clock.now(),
                        **place,
                    )
                )
        children.append(
            Child(student_id=student.id, name=student.name, lessons=lessons, notes=notes[::-1])
        )
    return children


router.include_router(office)
router.include_router(mine)
