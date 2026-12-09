"""The office (and the director, who may do everything the office does)."""
import datetime as dt
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select

from st_common import auth, clock
from st_common.app import Db
from st_common.errors import not_found

from . import calendar, concerts, joining, lessons, people, setup, stats, summer, views
from .api_teacher import Mark, Window, get_windows, lessons_between, set_windows
from .models import (Application, Building, Concert, Course, DayOff, Enrolment, Family, Lesson, OpeningHours,
                     Participant, ProgramItem, Room, SchoolYear, Slot, Student,
                     SummerBooking, SummerCourse, Teacher)

router = APIRouter(prefix="/api/school", dependencies=[Depends(auth.staff)])


# ---------- setup ----------

@router.get("/setup")
def overview(s: Db):
    def all_(model, *order):
        return [views.row(x) for x in s.scalars(select(model).order_by(*order))]

    years = []
    for y in s.scalars(select(SchoolYear).order_by(SchoolYear.name)):
        years.append({**views.row(y), "terms": [views.row(t) for t in calendar.terms(s, y.id)],
                      "days_off": [views.row(d) for d in s.scalars(
                          select(DayOff).where(DayOff.year_id == y.id).order_by(DayOff.starts))]})
    current = calendar.current_term(s)
    return {"buildings": all_(Building, Building.name), "hours": all_(OpeningHours, OpeningHours.weekday),
            "rooms": all_(Room, Room.name), "courses": all_(Course, Course.kind, Course.name_cs),
            "teachers": all_(Teacher, Teacher.name), "years": years,
            "current_term_id": current.id if current else None, "today": clock.today()}


class Named(BaseModel):
    name: str = Field(min_length=1, max_length=100)


@router.post("/buildings")
def new_building(body: Named, s: Db):
    return views.row(setup.building(s, body.name))


class Hours(BaseModel):
    weekday: int = Field(ge=0, le=6)
    opens: dt.time | None = None
    closes: dt.time | None = None


@router.put("/buildings/{building_id}/hours")
def opening_hours(building_id: str, body: Hours, s: Db):
    setup.hours(s, building_id, body.weekday, body.opens, body.closes)
    return {}


class NewRoom(Named):
    building_id: str
    capacity: int = Field(ge=1, le=500)
    has_piano: bool = False
    grand_piano: bool = False
    drum_room: bool = False
    is_hall: bool = False


@router.post("/rooms")
def new_room(body: NewRoom, s: Db):
    return views.row(setup.room(s, **body.model_dump()))


class NewCourse(BaseModel):
    kind: Literal["individual", "group"]
    name_cs: str = Field(min_length=1, max_length=100)
    name_en: str = Field(min_length=1, max_length=100)
    instrument: str | None = None
    duration: int | None = Field(None, ge=15, le=240)
    capacity: int = Field(1, ge=1, le=100)
    age_min: int | None = None
    age_max: int | None = None
    price_code: str | None = Field(None, max_length=30)


@router.post("/courses")
def new_course(body: NewCourse, s: Db):
    return views.row(setup.course(s, **body.model_dump()))


class Year(BaseModel):
    name: str = Field(min_length=4, max_length=20)
    first_starts: dt.date
    first_ends: dt.date
    second_starts: dt.date
    second_ends: dt.date


@router.post("/years")
def new_year(body: Year, s: Db):
    y = calendar.create_year(s, body.name, (body.first_starts, body.first_ends),
                             (body.second_starts, body.second_ends))
    return views.row(y)


class Break(Named):
    starts: dt.date
    ends: dt.date


@router.post("/years/{year_id}/daysoff")
def new_break(year_id: str, body: Break, s: Db):
    return views.row(calendar.add_day_off(s, year_id, body.starts, body.ends, body.name))


@router.delete("/daysoff/{day_off_id}")
def drop_break(day_off_id: str, s: Db):
    calendar.remove_day_off(s, day_off_id)
    return {}


# ---------- families and teachers ----------

@router.get("/families")
def families(s: Db, q: str = ""):
    query = select(Family).order_by(Family.name)
    if q:
        like = f"%{q.lower()}%"
        kids = select(Student.family_id).where(func.lower(Student.name).like(like))
        query = query.where(or_(func.lower(Family.name).like(like), Family.email.like(like), Family.id.in_(kids)))
    out = []
    for f in s.scalars(query.limit(500)):
        names = s.scalars(select(Student.name).where(Student.family_id == f.id).order_by(Student.name))
        out.append({**views.row(f), "students": list(names)})
    return out


@router.get("/families/{family_id}")
def family(family_id: str, s: Db):
    f = s.get(Family, family_id)
    if f is None:
        raise not_found()
    students = list(s.scalars(select(Student).where(Student.family_id == f.id)))
    rows = s.scalars(select(Enrolment).where(Enrolment.student_id.in_([x.id for x in students])))
    return {**views.row(f), "students": [views.row(x) for x in students],
            "enrolments": [views.enrolment(s, e) for e in rows]}


class NewFamily(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=200)
    phone: str = Field("", max_length=40)
    language: Literal["cs", "en"] = "cs"


@router.post("/families")
def new_family(body: NewFamily, s: Db):
    return views.row(people.create_family(s, **body.model_dump()))


@router.put("/families/{family_id}")
def change_family(family_id: str, body: NewFamily, s: Db):
    return views.row(people.update_family(s, family_id, **body.model_dump()))


class Left(BaseModel):
    left_on: dt.date


@router.post("/families/{family_id}/left")
def left(family_id: str, body: Left, s: Db):
    people.mark_left(s, family_id, body.left_on)
    return {}


@router.get("/teachers/{teacher_id}/availability")
def availability(teacher_id: str, s: Db):
    return get_windows(s, teacher_id)


@router.put("/teachers/{teacher_id}/availability")
def change_availability(teacher_id: str, body: list[Window], s: Db):
    if s.get(Teacher, teacher_id) is None:
        raise not_found()
    set_windows(s, teacher_id, body)
    return {}


class Days(BaseModel):
    first: dt.date
    last: dt.date


@router.post("/teachers/{teacher_id}/cancel-days")
def ill(teacher_id: str, body: Days, s: Db):
    return {"cancelled": lessons.cancel_teacher_days(s, teacher_id, body.first, body.last)}


# ---------- joining ----------

@router.get("/applications")
def applications(s: Db, status: str = ""):
    wanted = (status,) if status else joining.OPEN + ("declined",)
    position: dict[str, int] = {}
    out = []
    for a in s.scalars(select(Application).where(Application.status.in_(wanted)).order_by(Application.created_at)):
        student = s.get(Student, a.student_id)
        course = s.get(Course, a.course_id)
        place = None
        if a.status == "waiting":
            place = position[a.course_id] = position.get(a.course_id, 0) + 1
        trial = s.scalar(select(Lesson).join(Participant).where(
            Participant.student_id == a.student_id, Lesson.course_id == a.course_id, Lesson.kind == "trial",
            Lesson.state == "scheduled").order_by(Lesson.date.desc()).limit(1))
        out.append({**views.row(a), "student_name": student.name, "birth_date": student.birth_date,
                    "family": views.row(s.get(Family, student.family_id)), "course_cs": course.name_cs,
                    "course_kind": course.kind, "position": place,
                    "trial": views.lesson(s, trial, with_people=False) if trial else None})
    return out


class OfficeApplication(BaseModel):
    family_id: str
    child_name: str = Field(min_length=1, max_length=100)
    birth_date: dt.date
    course_id: str
    duration: int | None = None
    preferred: str = ""
    experience: str = ""


@router.post("/applications")
def new_application(body: OfficeApplication, s: Db):
    f = s.get(Family, body.family_id)
    if f is None:
        raise not_found()
    a = joining.apply(s, parent_name=f.name, email=f.email, phone=f.phone, language=f.language, **body.model_dump())
    return views.row(a)


class Trial(BaseModel):
    teacher_id: str
    room_id: str
    date: dt.date
    start: dt.time


@router.post("/applications/{application_id}/trial")
def trial(application_id: str, body: Trial, s: Db):
    joining.trial(s, application_id, body.teacher_id, body.room_id, body.date, body.start)
    return {}


class Offer(BaseModel):
    term_id: str
    teacher_id: str
    room_id: str
    weekday: int = Field(ge=0, le=6)
    start: dt.time
    starts: dt.date | None = None


@router.post("/applications/{application_id}/offer-individual")
def offer_individual(application_id: str, body: Offer, s: Db):
    joining.offer_individual(s, application_id, **body.model_dump())
    return {}


class GroupOffer(BaseModel):
    slot_id: str
    starts: dt.date | None = None


@router.post("/applications/{application_id}/offer-group")
def offer_group(application_id: str, body: GroupOffer, s: Db):
    joining.offer_group(s, application_id, body.slot_id, body.starts)
    return {}


@router.post("/applications/{application_id}/{action}")
def application_action(application_id: str, action: str, s: Db):
    actions = {"wait": joining.wait, "withdraw": joining.withdraw}
    if action not in actions:
        raise not_found()
    actions[action](s, application_id)
    return {}


# ---------- timetable ----------

@router.get("/slots")
def slots(term_id: str, s: Db):
    rows = s.scalars(select(Slot).where(Slot.term_id == term_id, Slot.active.is_(True))
                     .order_by(Slot.weekday, Slot.start))
    return [views.slot(s, x) for x in rows]


class GroupSlot(BaseModel):
    course_id: str
    term_id: str
    teacher_id: str
    room_id: str
    weekday: int = Field(ge=0, le=6)
    start: dt.time


@router.post("/slots")
def new_slot(body: GroupSlot, s: Db):
    return views.row(joining.create_group_slot(s, **body.model_dump()))


class LastDay(BaseModel):
    last_day: dt.date


@router.post("/enrolments/{enrolment_id}/end")
def end(enrolment_id: str, body: LastDay, s: Db):
    joining.end(s, enrolment_id, body.last_day)
    return {}


@router.get("/lessons")
def all_lessons(first: dt.date, last: dt.date, s: Db, teacher_id: str | None = None):
    return lessons_between(s, first, last, teacher_id)


@router.get("/lessons/to-move")
def to_move(s: Db):
    return [views.lesson(s, x) for x in lessons.to_move(s)]


class Cancel(BaseModel):
    by: Literal["teacher", "school"]


@router.post("/lessons/{lesson_id}/cancel")
def cancel(lesson_id: str, body: Cancel, s: Db):
    lessons.cancel(s, lesson_id, by=body.by)
    return {}


class Move(BaseModel):
    date: dt.date
    start: dt.time
    room_id: str


@router.post("/lessons/{lesson_id}/move")
def move(lesson_id: str, body: Move, s: Db):
    lessons.move(s, lesson_id, body.date, body.start, body.room_id)
    return {}


@router.post("/participants/{participant_id}/mark")
def office_mark(participant_id: str, body: Mark, s: Db):
    p = s.get(Participant, participant_id)
    if p is None:
        raise not_found()
    lessons.mark(s, s.get(Lesson, p.lesson_id).teacher_id, participant_id, body.mark, body.note)
    return {}


class ChangePlace(BaseModel):
    from_date: dt.date
    teacher_id: str | None = None
    room_id: str | None = None
    weekday: int | None = Field(None, ge=0, le=6)
    start: dt.time | None = None
    slot_id: str | None = None


@router.post("/enrolments/{enrolment_id}/change")
def change_place(enrolment_id: str, body: ChangePlace, s: Db):
    joining.change_place(s, enrolment_id, **body.model_dump())
    return {}


class Reenrolment(BaseModel):
    from_term_id: str
    to_term_id: str
    confirm_by: dt.date


@router.get("/reenrolment")
def going_on(term_id: str, s: Db):
    return [{**views.enrolment(s, e), "unpaid": unpaid} for e, unpaid in joining.going_on(s, term_id)]


@router.post("/reenrolment")
def reenrolment(body: Reenrolment, s: Db):
    return joining.open_reenrolment(s, body.from_term_id, body.to_term_id, body.confirm_by)


@router.post("/refunds/run")
def refunds(s: Db):
    lessons.run_refunds(s)
    return {}


# ---------- concerts ----------

@router.get("/concerts")
def all_concerts(s: Db):
    out = []
    for c in s.scalars(select(Concert).order_by(Concert.date.desc())):
        items = s.scalars(select(ProgramItem).where(ProgramItem.concert_id == c.id))
        program = []
        for i in items:
            student = s.get(Student, i.student_id)
            program.append({**views.row(i), "student_name": student.name, "photo_consent": student.photo_consent,
                            "teacher_name": s.get(Teacher, i.teacher_id).name})
        out.append({**views.row(c), "room_name": s.get(Room, c.room_id).name, "program": program})
    return out


class NewConcert(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    date: dt.date
    start: dt.time
    end: dt.time
    room_id: str


@router.post("/concerts")
def new_concert(body: NewConcert, s: Db):
    return views.row(concerts.create(s, body.title, body.date, body.start, body.end, body.room_id))


class Item(BaseModel):
    student_id: str
    teacher_id: str
    piece: str = Field(min_length=1, max_length=200)


@router.post("/concerts/{concert_id}/items")
def new_item(concert_id: str, body: Item, s: Db):
    return {"cancelled": concerts.add_item(s, concert_id, body.student_id, body.teacher_id, body.piece)}


@router.delete("/concerts/{concert_id}")
def drop_concert(concert_id: str, s: Db):
    concerts.remove(s, concert_id)
    return {}


# ---------- summer course ----------

@router.get("/summer")
def summer_list(s: Db):
    out = []
    for c in s.scalars(select(SummerCourse).order_by(SummerCourse.first_day.desc())):
        bookings = []
        rows = s.execute(select(SummerBooking, Student, Family)
                         .join(Student, Student.id == SummerBooking.student_id)
                         .join(Family, Family.id == Student.family_id)
                         .where(SummerBooking.course_id == c.id).order_by(Student.name))
        for b, student, f in rows:
            if b.status == "paying" and b.held_until < clock.now():
                continue  # never paid
            bookings.append({"id": b.id, "status": b.status, "student_name": student.name,
                             "birth_date": student.birth_date, "family_name": f.name, "email": f.email,
                             "phone": f.phone})
        out.append({**views.row(c), "last_day": summer.last_day(c), "room_name": s.get(Room, c.room_id).name,
                    "booked": sum(b["status"] == "booked" for b in bookings), "bookings": bookings})
    return out


class NewSummerCourse(BaseModel):
    first_day: dt.date
    room_id: str
    price: int = Field(gt=0, le=100_000)


@router.post("/summer", dependencies=[Depends(auth.director)])
def new_summer_course(body: NewSummerCourse, s: Db):
    return views.row(summer.create(s, body.first_day, body.room_id, body.price))


# ---------- numbers ----------

@router.get("/stats")
def numbers(s: Db, term_id: str | None = None):
    term = calendar.get_term(s, term_id) if term_id else calendar.current_term(s)
    if term is None:
        return {"courses": [], "rooms": []}
    return stats.term_numbers(s, term)
