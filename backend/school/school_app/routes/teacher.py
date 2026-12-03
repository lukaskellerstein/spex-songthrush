"""The teacher's work. A teacher sees only their own students."""
from datetime import date, timedelta

from fastapi import APIRouter, Depends
from pydantic import BaseModel, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from st_common import clock
from st_common.auth import User, staff_only, teacher_only
from st_common.clock import hhmm
from st_common.errors import forbidden

from .. import lessons, publish, timetable
from ..models import (Attendance, Availability, Building, Enrolment, FreeTime, Lesson, Room, Teacher)
from .common import (DB, MarkBody, Time, Weekday, lesson_view, lessons_between, teacher_of)

router = APIRouter()
OnlyTeacher = Depends(teacher_only)
Staff = Depends(staff_only)


class Hours(BaseModel):
    building_id: str
    weekday: Weekday
    start: Time
    end: Time

    @model_validator(mode="after")
    def ordered(self):
        if self.start >= self.end:
            raise ValueError("the start must be before the end")
        return self


class NewFreeTime(BaseModel):
    room_id: str
    date: date
    start: Time
    duration: int


@router.get("/teacher/lessons")
def my_lessons(first: date, last: date, user: User = OnlyTeacher, db: Session = DB) -> list:
    return [lesson_view(x, contacts=True)
            for x in lessons_between(db, first, last, Lesson.teacher_id == user.id)]


@router.get("/teacher/unmarked")
def unmarked(user: User = OnlyTeacher, db: Session = DB) -> list:
    now = clock.now()
    rows = lessons_between(db, date(2000, 1, 1), now.date(), Lesson.teacher_id == user.id,
                           Lesson.marked_at.is_(None), Lesson.cancelled_by.is_(None))
    return [lesson_view(x, contacts=True) for x in rows if lessons.starts(x) <= now]


@router.post("/lessons/{lesson_id}/mark")
def mark(lesson_id: str, body: MarkBody, user: User = Staff, db: Session = DB) -> dict:
    timetable.lock(db)
    item = timetable.get(db, Lesson, lesson_id)
    if user.role == "teacher" and item.teacher_id != user.id:
        raise forbidden()
    lessons.mark(db, item, body.cancelled, {m.child_id: (m.mark, m.note) for m in body.marks})
    return {}


@router.get("/teacher/students")
def my_students(user: User = OnlyTeacher, db: Session = DB) -> list:
    """Name, the parents' phone and email, and the notes. Nothing else."""
    today = clock.today()
    children = {}
    for e in db.scalars(select(Enrolment)):
        if e.slot.teacher_id == user.id and e.term.end_date >= today and (
                e.end_date is None or e.end_date >= today):
            children[e.child_id] = e.child
    # Students of make-up, trial or moved lessons that are still to come.
    for a in db.scalars(select(Attendance).join(Lesson, Attendance.lesson_id == Lesson.id).where(
            Lesson.teacher_id == user.id, Lesson.date >= today)):
        children[a.child_id] = a.child
    notes: dict[str, list] = {}
    for a, x in db.execute(
            select(Attendance, Lesson).join(Lesson, Attendance.lesson_id == Lesson.id)
            .where(Lesson.teacher_id == user.id, Attendance.child_id.in_(list(children)), Attendance.note != "")
            .order_by(Lesson.date.desc())).unique():
        notes.setdefault(a.child_id, []).append({"date": x.date.isoformat(), "note": a.note})
    return [{"child_id": c.id, "name": c.name, "parent": c.family.parent_name, "phone": c.family.phone,
             "email": c.family.email, "notes": notes.get(c.id, [])}
            for c in sorted(children.values(), key=lambda c: (c.last_name, c.first_name))]


def places_view(db: Session) -> dict:
    return {
        "buildings": [{"id": b.id, "name": b.name,
                       "hours": {k: [hhmm(a), hhmm(z)] for k, (a, z) in b.hours.items()}}
                      for b in db.scalars(select(Building).order_by(Building.name))],
        "rooms": [{"id": r.id, "name": r.name, "building_id": r.building_id, "building": r.building.name,
                   "capacity": r.capacity, "has_piano": r.has_piano, "grand_piano": r.grand_piano,
                   "drum_room": r.drum_room, "is_hall": r.is_hall}
                  for r in db.scalars(select(Room).order_by(Room.building_id, Room.name))],
    }


@router.get("/places")
def places(user: User = Staff, db: Session = DB) -> dict:
    return places_view(db)


def availability_view(db: Session, teacher_id: str) -> list:
    rows = db.scalars(select(Availability).where(Availability.teacher_id == teacher_id)
                      .order_by(Availability.weekday, Availability.start_min))
    return [{"building_id": a.building_id, "weekday": a.weekday, "start": hhmm(a.start_min),
             "end": hhmm(a.end_min)} for a in rows]


@router.get("/teacher/me")
def me(user: User = OnlyTeacher, db: Session = DB) -> dict:
    teacher = teacher_of(db, user)
    free = db.scalars(select(FreeTime).where(
        FreeTime.teacher_id == user.id, FreeTime.date >= clock.today() - timedelta(days=1))
        .order_by(FreeTime.date, FreeTime.start_min))
    return {"id": teacher.id, "name": teacher.name, "phone": teacher.phone, "teaches": teacher.teaches,
            "availability": availability_view(db, teacher.id),
            "free_times": [{"id": f.id, "date": f.date.isoformat(), "start": hhmm(f.start_min),
                            "duration": f.duration, **publish.place_of(f.room),
                            "booked": f.lesson_id is not None} for f in free]}


@router.put("/teachers/{teacher_id}/availability")
def set_availability(teacher_id: str, body: list[Hours], user: User = Staff, db: Session = DB) -> dict:
    """When a teacher can teach, for each building. Lessons already planned stay."""
    if user.role == "teacher" and teacher_id != user.id:
        raise forbidden()
    timetable.get(db, Teacher, teacher_id)
    for row in db.scalars(select(Availability).where(Availability.teacher_id == teacher_id)):
        db.delete(row)
    for h in body:
        timetable.get(db, Building, h.building_id)
        db.add(Availability(teacher_id=teacher_id, building_id=h.building_id, weekday=h.weekday,
                            start_min=h.start, end_min=h.end))
    return {}


@router.post("/teacher/free-times")
def add_free_time(body: NewFreeTime, user: User = OnlyTeacher, db: Session = DB) -> dict:
    if body.duration not in (30, 45, 60):
        raise forbidden()
    free = lessons.add_free_time(db, teacher_of(db, user), timetable.get(db, Room, body.room_id), body.date,
                                 body.start, body.duration)
    return {"id": free.id}


@router.delete("/teacher/free-times/{free_id}")
def remove_free_time(free_id: str, user: User = OnlyTeacher, db: Session = DB) -> dict:
    timetable.lock(db)
    free = timetable.get(db, FreeTime, free_id)
    if free.teacher_id != user.id or free.lesson_id:
        raise forbidden()
    db.delete(free)
    return {}
