"""What a teacher does: mark lessons, see own students, say when they can teach."""
import datetime as dt

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import delete, select

from st_common import auth, clock
from st_common.app import Db
from st_common.errors import ApiError, not_found

from . import lessons, people, views
from .models import Availability, Building, FreeTime, Lesson, Room

router = APIRouter(prefix="/api/school")
Teacher = Depends(auth.teacher)


def lessons_between(s, first: dt.date, last: dt.date, teacher_id: str | None = None) -> list[dict]:
    if last < first or (last - first).days > 62:
        raise ApiError("bad_dates")
    query = select(Lesson).where(Lesson.date >= first, Lesson.date <= last, Lesson.state != "removed")
    if teacher_id:
        query = query.where(Lesson.teacher_id == teacher_id)
    return [views.lesson(s, x) for x in s.scalars(query.order_by(Lesson.date, Lesson.start))]


@router.get("/teacher/lessons")
def my_lessons(first: dt.date, last: dt.date, s: Db, who=Teacher):
    return lessons_between(s, first, last, who.user_id)


class Mark(BaseModel):
    mark: str | None = None
    note: str | None = Field(None, max_length=2000)


@router.post("/teacher/participants/{participant_id}/mark")
def mark(participant_id: str, body: Mark, s: Db, who=Teacher):
    lessons.mark(s, who.user_id, participant_id, body.mark, body.note)
    return {}


@router.get("/teacher/students")
def students(s: Db, who=Teacher):
    return people.teacher_students(s, who.user_id)


@router.get("/rooms")
def rooms(s: Db, who=Depends(auth.require("teacher", "office", "director"))):
    return {"buildings": [views.row(b) for b in s.scalars(select(Building).order_by(Building.name))],
            "rooms": [views.row(r) for r in s.scalars(select(Room).order_by(Room.name))]}


class Window(BaseModel):
    building_id: str
    weekday: int = Field(ge=0, le=6)
    starts: dt.time
    ends: dt.time


def get_windows(s, teacher_id: str) -> list[dict]:
    rows = s.scalars(select(Availability).where(Availability.teacher_id == teacher_id)
                     .order_by(Availability.weekday, Availability.starts))
    return [views.row(a) for a in rows]


def set_windows(s, teacher_id: str, windows: list[Window]) -> None:
    s.execute(delete(Availability).where(Availability.teacher_id == teacher_id))
    for w in windows:
        people.add_availability(s, teacher_id, w.building_id, w.weekday, w.starts, w.ends)


@router.get("/teacher/availability")
def availability(s: Db, who=Teacher):
    return get_windows(s, who.user_id)


@router.put("/teacher/availability")
def change_availability(body: list[Window], s: Db, who=Teacher):
    set_windows(s, who.user_id, body)
    return {}


@router.get("/teacher/freetimes")
def free_times(s: Db, who=Teacher):
    rows = s.scalars(select(FreeTime).where(FreeTime.teacher_id == who.user_id, FreeTime.date >= clock.today())
                     .order_by(FreeTime.date, FreeTime.start))
    return [{**views.row(f), "room_name": s.get(Room, f.room_id).name} for f in rows]


class NewFreeTime(BaseModel):
    room_id: str
    date: dt.date
    start: dt.time
    duration: int


@router.post("/teacher/freetimes")
def offer(body: NewFreeTime, s: Db, who=Teacher):
    return views.row(lessons.offer_free_time(s, who.user_id, body.room_id, body.date, body.start, body.duration))


@router.delete("/teacher/freetimes/{free_time_id}")
def withdraw(free_time_id: str, s: Db, who=Teacher):
    ft = s.get(FreeTime, free_time_id)
    if ft is None or ft.teacher_id != who.user_id:
        raise not_found()
    if ft.lesson_id:
        raise ApiError("time_taken")
    s.delete(ft)
    return {}
