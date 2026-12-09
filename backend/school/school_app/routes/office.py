"""The office's work: places, the school year, teachers, families, joining, the timetable."""
from datetime import date
from datetime import date as Day

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from st_common import clock
from st_common.auth import User, office_only
from st_common.clock import hhmm
from st_common.errors import AppError

from .. import concerts, families, joining, lessons, publish, stats, timetable
from ..models import (DURATIONS, GROUP_KINDS, INSTRUMENTS, Application, Break, Building, Child, Concert,
                      ConcertItem, Continuation, Enrolment, Family, GroupCourse, Lesson, Offer, Room, Slot,
                      SummerCourse, Teacher, Term)
from .common import DB, MarkBody, Time, Weekday, lesson_view, lessons_between, slot_view, term_view
from .teacher import availability_view, places_view

router = APIRouter(prefix="/office", dependencies=[Depends(office_only)])


class Dates(BaseModel):
    start: date
    end: date

    @model_validator(mode="after")
    def ordered(self):
        if self.start > self.end:
            raise ValueError("the start must not be after the end")
        return self


class NewTerm(Dates):
    school_year: str = Field(pattern=r"^\d{4}/\d{2}$")
    number: int = Field(ge=1, le=2)


class NewBreak(Dates):
    school_year: str = Field(pattern=r"^\d{4}/\d{2}$")
    name: str = Field(min_length=1, max_length=100)


class BuildingBody(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    hours: dict[str, tuple[Time, Time]]


class RoomBody(BaseModel):
    building_id: str
    name: str = Field(min_length=1, max_length=100)
    capacity: int = Field(ge=1, le=500)
    has_piano: bool = False
    grand_piano: bool = False
    drum_room: bool = False
    is_hall: bool = False


class GroupBody(BaseModel):
    name_cs: str = Field(min_length=1, max_length=100)
    name_en: str = Field(min_length=1, max_length=100)
    kind: str
    duration: int
    capacity: int = Field(ge=1, le=100)
    age_min: int = Field(ge=0, le=120)
    age_max: int = Field(ge=0, le=120)
    active: bool = True


class TeacherBody(BaseModel):
    phone: str = Field("", max_length=50)
    teaches: list[str]


class CancelDays(Dates):
    reason: str = Field("", max_length=300)


class FamilyBody(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    email: str = Field(max_length=200, pattern=r"^[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+$")
    phone: str = Field("", max_length=50)
    language: str = Field(pattern="^(cs|en)$")
    address: str = Field("", max_length=300)


class Trial(BaseModel):
    lesson_id: str | None = None  # a group's lesson
    date: Day | None = None
    start: Time | None = None
    teacher_id: str | None = None
    room_id: str | None = None
    duration: int = 30


class OfferBody(BaseModel):
    term_id: str
    start_date: date
    slot_id: str | None = None
    teacher_id: str | None = None
    room_id: str | None = None
    weekday: Weekday | None = None
    start: Time | None = None
    duration: int | None = None


class NewSlot(BaseModel):
    term_id: str
    group_course_id: str
    teacher_id: str
    room_id: str
    weekday: Weekday
    start: Time


class SlotChange(BaseModel):
    from_date: date
    teacher_id: str
    room_id: str
    weekday: Weekday
    start: Time


class EndBody(BaseModel):
    end_date: date


class CancelBody(BaseModel):
    by: str = Field(pattern="^(teacher|school)$")
    reason: str = Field("", max_length=300)


class MoveBody(BaseModel):
    date: date
    start: Time
    room_id: str
    teacher_id: str


class ExcuseBody(BaseModel):
    child_id: str


class Deadline(BaseModel):
    deadline: date


class ConcertBody(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    date: date
    start: Time
    duration: int = Field(ge=15, le=360)


class ProgramItem(BaseModel):
    child_id: str
    teacher_id: str
    piece: str = Field(min_length=1, max_length=300)


# --- places and the school year -------------------------------------------------------------

@router.get("/places")
def places(db: Session = DB) -> dict:
    return places_view(db)


@router.post("/buildings")
def add_building(body: BuildingBody, db: Session = DB) -> dict:
    item = Building(name=body.name, hours={k: list(v) for k, v in body.hours.items()})
    db.add(item)
    db.flush()
    return {"id": item.id}


@router.patch("/buildings/{building_id}")
def change_building(building_id: str, body: BuildingBody, db: Session = DB) -> dict:
    item = timetable.get(db, Building, building_id)
    item.name, item.hours = body.name, {k: list(v) for k, v in body.hours.items()}
    return {}


@router.post("/rooms")
def add_room(body: RoomBody, db: Session = DB) -> dict:
    timetable.get(db, Building, body.building_id)
    item = Room(**body.model_dump())
    db.add(item)
    db.flush()
    return {"id": item.id}


@router.patch("/rooms/{room_id}")
def change_room(room_id: str, body: RoomBody, db: Session = DB) -> dict:
    item = timetable.get(db, Room, room_id)
    for key, value in body.model_dump().items():
        setattr(item, key, value)
    return {}


@router.get("/terms")
def terms(db: Session = DB) -> dict:
    return {
        "terms": [term_view(t) for t in db.scalars(select(Term).order_by(Term.start_date))],
        "breaks": [{"id": b.id, "school_year": b.school_year, "name": b.name,
                    "start": b.start_date.isoformat(), "end": b.end_date.isoformat()}
                   for b in db.scalars(select(Break).order_by(Break.start_date))],
    }


def _no_overlap(db: Session, body: NewTerm, own: str | None = None) -> None:
    other = db.scalar(select(Term.id).where(Term.start_date <= body.end, Term.end_date >= body.start,
                                            Term.id != (own or "")).limit(1))
    if other:
        raise AppError("terms_overlap")


@router.post("/terms")
def add_term(body: NewTerm, db: Session = DB) -> dict:
    _no_overlap(db, body)
    if db.scalar(select(Term.id).where(Term.school_year == body.school_year, Term.number == body.number)):
        raise AppError("term_exists")
    item = Term(school_year=body.school_year, number=body.number, start_date=body.start, end_date=body.end)
    db.add(item)
    db.flush()
    publish.term(db, item)
    return {"id": item.id}


@router.patch("/terms/{term_id}")
def change_term(term_id: str, body: NewTerm, db: Session = DB) -> dict:
    """Dates of a term can change only while nothing is planned in it."""
    item = timetable.get(db, Term, term_id)
    if db.scalar(select(Slot.id).where(Slot.term_id == term_id).limit(1)):
        raise AppError("term_in_use")
    _no_overlap(db, body, term_id)
    item.school_year, item.number = body.school_year, body.number
    item.start_date, item.end_date = body.start, body.end
    publish.term(db, item)
    return {}


@router.post("/breaks")
def add_break(body: NewBreak, db: Session = DB) -> dict:
    timetable.lock(db)
    item = Break(school_year=body.school_year, name=body.name, start_date=body.start, end_date=body.end)
    db.add(item)
    db.flush()
    timetable.apply_breaks(db, body.school_year)
    return {"id": item.id}


@router.delete("/breaks/{break_id}")
def remove_break(break_id: str, db: Session = DB) -> dict:
    timetable.lock(db)
    item = timetable.get(db, Break, break_id)
    year = item.school_year
    db.delete(item)
    db.flush()
    timetable.apply_breaks(db, year)
    return {}


# --- group courses and teachers ------------------------------------------------------------

@router.get("/group-courses")
def group_courses(db: Session = DB) -> list:
    return [{k: getattr(g, k) for k in ("id", "name_cs", "name_en", "kind", "duration", "capacity",
                                         "age_min", "age_max", "active")}
            for g in db.scalars(select(GroupCourse).order_by(GroupCourse.name_cs))]


def _check_group(body: GroupBody) -> None:
    if body.kind not in GROUP_KINDS or body.duration not in DURATIONS or body.age_min > body.age_max:
        raise AppError("bad_course", 422)


@router.post("/group-courses")
def add_group(body: GroupBody, db: Session = DB) -> dict:
    _check_group(body)
    item = GroupCourse(**body.model_dump())
    db.add(item)
    db.flush()
    return {"id": item.id}


@router.patch("/group-courses/{course_id}")
def change_group(course_id: str, body: GroupBody, db: Session = DB) -> dict:
    _check_group(body)
    item = timetable.get(db, GroupCourse, course_id)
    for key, value in body.model_dump().items():
        setattr(item, key, value)
    return {}


@router.get("/teachers")
def teachers(db: Session = DB) -> list:
    return [{"id": t.id, "name": t.name, "email": t.email, "phone": t.phone, "teaches": t.teaches,
             "active": t.active, "availability": availability_view(db, t.id)}
            for t in db.scalars(select(Teacher).order_by(Teacher.name))]


@router.patch("/teachers/{teacher_id}")
def change_teacher(teacher_id: str, body: TeacherBody, db: Session = DB) -> dict:
    item = timetable.get(db, Teacher, teacher_id)
    if set(body.teaches) - set(INSTRUMENTS + GROUP_KINDS):
        raise AppError("bad_course", 422)
    item.phone, item.teaches = body.phone, body.teaches
    return {}


@router.post("/teachers/{teacher_id}/cancel-days")
def cancel_days(teacher_id: str, body: CancelDays, db: Session = DB) -> dict:
    teacher = timetable.get(db, Teacher, teacher_id)
    return {"cancelled": lessons.cancel_teacher_days(db, teacher, body.start, body.end, body.reason)}


# --- families ------------------------------------------------------------------------------

def _family_row(f: Family) -> dict:
    return {"id": f.id, "name": f.parent_name, "email": f.email, "phone": f.phone, "language": f.language,
            "address": f.address, "left_on": f.left_on.isoformat() if f.left_on else None,
            "makeup_blocked": f.makeup_blocked,
            "children": [{"id": c.id, "name": c.name, "birth_date": c.birth_date.isoformat(),
                          "photo_consent": c.photo_consent} for c in f.children]}


@router.get("/families")
def list_families(db: Session = DB) -> list:
    return [_family_row(f) for f in db.scalars(select(Family).order_by(Family.parent_name))]


@router.get("/families/{family_id}")
def family_detail(family_id: str, db: Session = DB) -> dict:
    family = timetable.get(db, Family, family_id)
    ids = [c.id for c in family.children]
    enrolments = db.scalars(select(Enrolment).where(Enrolment.child_id.in_(ids))).all()
    return _family_row(family) | {"enrolments": [
        slot_view(e.slot) | {
            "id": e.id, "slot_id": e.slot_id, "child": e.child.name, "term": term_view(e.term),
            "from": e.start_date.isoformat(), "to": e.end_date.isoformat() if e.end_date else None}
        for e in sorted(enrolments, key=lambda e: (e.term.start_date, e.child.name), reverse=True)]}


@router.patch("/families/{family_id}")
def change_family(family_id: str, body: FamilyBody, db: Session = DB) -> dict:
    family = timetable.get(db, Family, family_id)
    email = body.email.lower()
    if db.scalar(select(Family.id).where(Family.email == email, Family.id != family_id)):
        raise AppError("email_taken")
    family.parent_name, family.email, family.phone = body.name, email, body.phone
    family.language, family.address = body.language, body.address
    publish.family(db, family)
    return {}


@router.post("/families/{family_id}/leave")
def family_leaves(family_id: str, db: Session = DB) -> dict:
    families.leave(db, timetable.get(db, Family, family_id))
    return {}


# --- joining -------------------------------------------------------------------------------

def _application_row(db: Session, a: Application) -> dict:
    offer = db.scalar(select(Offer).where(Offer.application_id == a.id, Offer.status == "pending"))
    existing = a.family_id or db.scalar(select(Family.id).where(Family.email == a.email))
    return {"id": a.id, "status": a.status, "parent_name": a.parent_name, "email": a.email, "phone": a.phone,
            "language": a.language, "child": f"{a.first_name} {a.last_name}", "child_id": a.child_id,
            "birth_date": a.birth_date.isoformat(), "course": publish.course_of(a),
            "preferred_times": a.preferred_times, "experience": a.experience,
            "sent": a.created_at.isoformat(), "family_id": existing,
            "offer": offer and {"id": offer.id, "weekday": offer.weekday, "start": hhmm(offer.start_min),
                                "teacher_name": offer.teacher.name, **publish.place_of(offer.room)}}


@router.get("/applications")
def applications(db: Session = DB) -> list:
    return [_application_row(db, a)
            for a in db.scalars(select(Application).order_by(Application.created_at))]


@router.get("/waiting-list")
def waiting(db: Session = DB) -> list:
    """For each instrument and group, who is first, and how many places a group has free."""
    result: dict[tuple, dict] = {}
    for a in joining.waiting_list(db):
        key = (a.instrument, a.group_course_id)
        if key not in result:
            free = None
            if a.group_course_id:
                slots = db.scalars(select(Slot).join(Term, Slot.term_id == Term.id).where(
                    Slot.group_course_id == a.group_course_id, Term.end_date >= clock.today())
                    .order_by(Term.start_date)).all()
                free = sum(max(0, s.group_course.capacity - joining.group_taken(db, s))
                           for s in slots if s.term_id == slots[0].term_id) if slots else 0
            course = publish.course_of(a) | {"duration": None}
            result[key] = {"course": course, "free_places": free, "applications": []}
        result[key]["applications"].append(_application_row(db, a))
    return list(result.values())


@router.post("/applications/{application_id}/trial")
def trial(application_id: str, body: Trial, db: Session = DB) -> dict:
    app = timetable.get(db, Application, application_id)
    if body.lesson_id:
        joining.invite_to_group_trial(db, app, timetable.get(db, Lesson, body.lesson_id))
    else:
        if not (body.date and body.start is not None and body.duration in DURATIONS):
            raise AppError("incomplete_place", 422)
        joining.invite_to_individual_trial(
            db, app, body.date, body.start, timetable.get(db, Teacher, body.teacher_id),
            timetable.get(db, Room, body.room_id), body.duration)
    return {}


@router.post("/applications/{application_id}/offer")
def make_offer(application_id: str, body: OfferBody, db: Session = DB) -> dict:
    app = timetable.get(db, Application, application_id)
    if body.duration is not None and body.duration not in DURATIONS:
        raise AppError("incomplete_place", 422)
    item = joining.offer(
        db, app, timetable.get(db, Term, body.term_id), body.start_date,
        group_slot=timetable.get(db, Slot, body.slot_id) if body.slot_id else None,
        teacher=timetable.get(db, Teacher, body.teacher_id) if body.teacher_id else None,
        room=timetable.get(db, Room, body.room_id) if body.room_id else None,
        weekday=body.weekday, start=body.start, duration=body.duration)
    return {"id": item.id}


@router.post("/applications/{application_id}/waitlist")
def waitlist(application_id: str, db: Session = DB) -> dict:
    joining.to_waiting_list(db, timetable.get(db, Application, application_id))
    return {}


@router.post("/applications/{application_id}/close")
def close(application_id: str, db: Session = DB) -> dict:
    app = timetable.get(db, Application, application_id)
    if app.status in ("offered", "accepted"):
        raise AppError("application_not_open", state=app.status)
    app.status, app.closed_at = "closed", clock.now()
    return {}


@router.post("/offers/{offer_id}/{answer}")
def offer_answer(offer_id: str, answer: str, db: Session = DB) -> dict:
    """The office can answer for a parent who phones."""
    item = timetable.get(db, Offer, offer_id)
    if answer == "withdraw":
        joining.withdraw_offer(db, item)
    elif answer in ("accept", "decline"):
        joining.answer_offer(db, item, answer == "accept")
    else:
        raise AppError("not_found", 404, what="answer")
    return {}


# --- timetable -----------------------------------------------------------------------------

@router.get("/timetable")
def timetable_of(term_id: str, db: Session = DB) -> list:
    result = []
    for slot in db.scalars(select(Slot).where(Slot.term_id == term_id).order_by(Slot.weekday, Slot.start_min)):
        students = [{"enrolment_id": e.id, "child_id": e.child_id, "name": e.child.name,
                     "from": e.start_date.isoformat(), "to": e.end_date.isoformat() if e.end_date else None}
                    for e in slot.enrolments]
        group = slot.group_course
        result.append(slot_view(slot) | {
            "students": students,
            "capacity": group.capacity if group else 1,
            "taken": joining.group_taken(db, slot) if group else None})
    return result


@router.post("/slots")
def add_group_slot(body: NewSlot, db: Session = DB) -> dict:
    """The weekly time of a group in one term."""
    timetable.lock(db)
    term = timetable.get(db, Term, body.term_id)
    course = timetable.get(db, GroupCourse, body.group_course_id)
    teacher, room = timetable.get(db, Teacher, body.teacher_id), timetable.get(db, Room, body.room_id)
    timetable.check_weekly(db, term, teacher, room, body.weekday, body.start, course.duration, None, course,
                           [], max(term.start_date, clock.today()))
    slot = Slot(term_id=term.id, term=term, teacher_id=teacher.id, teacher=teacher, room_id=room.id, room=room,
                weekday=body.weekday, start_min=body.start, duration=course.duration,
                group_course_id=course.id, group_course=course, start_date=term.start_date)
    db.add(slot)
    db.flush()
    timetable.generate(db, slot, max(term.start_date, clock.today()))
    return {"id": slot.id}


@router.patch("/slots/{slot_id}")
def change_slot(slot_id: str, body: SlotChange, db: Session = DB) -> dict:
    joining.reschedule(db, timetable.get(db, Slot, slot_id), body.from_date,
                       timetable.get(db, Teacher, body.teacher_id), timetable.get(db, Room, body.room_id),
                       body.weekday, body.start)
    return {}


@router.post("/enrolments/{enrolment_id}/end")
def end(enrolment_id: str, body: EndBody, db: Session = DB) -> dict:
    joining.end_enrolment(db, timetable.get(db, Enrolment, enrolment_id), body.end_date)
    return {}


@router.get("/lessons")
def all_lessons(first: date, last: date, teacher_id: str | None = None, room_id: str | None = None,
                term_id: str | None = None, db: Session = DB) -> list:
    where = [column == value for column, value in
             ((Lesson.teacher_id, teacher_id), (Lesson.room_id, room_id), (Lesson.term_id, term_id)) if value]
    return [lesson_view(x, contacts=False) for x in lessons_between(db, first, last, *where)]


@router.get("/lessons/to-move")
def to_move(db: Session = DB) -> list:
    """Cancelled group lessons that still need another date."""
    # A cancelled lesson that was moved is done; if the new date was cancelled too, that one is listed.
    moved = select(Lesson.original_lesson_id).where(Lesson.original_lesson_id.is_not(None))
    rows = db.scalars(select(Lesson).join(Term, Lesson.term_id == Term.id).where(
        Lesson.group_course_id.is_not(None), Lesson.cancelled_by.is_not(None), Term.end_date >= clock.today(),
        Lesson.id.not_in(moved)).order_by(Lesson.date))
    return [lesson_view(x) for x in rows]


@router.post("/lessons/{lesson_id}/cancel")
def cancel(lesson_id: str, body: CancelBody, db: Session = DB) -> dict:
    timetable.lock(db)
    item = timetable.get(db, Lesson, lesson_id)
    if item.marked_at:
        raise AppError("lesson_marked")
    lessons.cancel(db, item, body.by, body.reason)
    return {}


@router.post("/lessons/{lesson_id}/restore")
def restore(lesson_id: str, db: Session = DB) -> dict:
    timetable.lock(db)
    lessons.restore(db, timetable.get(db, Lesson, lesson_id))
    return {}


@router.post("/lessons/{lesson_id}/move")
def move(lesson_id: str, body: MoveBody, db: Session = DB) -> dict:
    item = lessons.move_group_lesson(
        db, timetable.get(db, Lesson, lesson_id), body.date, body.start,
        timetable.get(db, Room, body.room_id), timetable.get(db, Teacher, body.teacher_id))
    return {"id": item.id}


@router.post("/lessons/{lesson_id}/excuse")
def excuse(lesson_id: str, body: ExcuseBody, db: Session = DB) -> dict:
    timetable.lock(db)
    return {"in_time": lessons.excuse(db, timetable.get(db, Lesson, lesson_id), body.child_id)}


# --- going on in the next term -------------------------------------------------------------

@router.post("/terms/{term_id}/continuations")
def open_continuations(term_id: str, body: Deadline, db: Session = DB) -> dict:
    return {"asked": joining.open_continuations(db, timetable.get(db, Term, term_id), body.deadline)}


@router.get("/continuations")
def continuations(term_id: str, db: Session = DB) -> list:
    rows = db.scalars(select(Continuation).where(Continuation.term_id == term_id))
    return [{"id": c.id, "child": c.enrolment.child.name, "family_id": c.enrolment.child.family_id,
             "course": publish.course_of(c.enrolment.slot), "teacher_name": c.enrolment.slot.teacher.name,
             "weekday": c.enrolment.slot.weekday, "start": hhmm(c.enrolment.slot.start_min),
             "deadline": c.deadline.isoformat(), "status": c.status,
             "unpaid": c.enrolment.child.family.makeup_blocked} for c in rows]


@router.post("/continuations/{continuation_id}/{answer}")
def continuation_answer(continuation_id: str, answer: str, db: Session = DB) -> dict:
    item = timetable.get(db, Continuation, continuation_id)
    if answer not in ("confirm", "decline"):
        raise AppError("not_found", 404, what="answer")
    joining.answer_continuation(db, item, answer == "confirm")
    return {}


# --- concerts ------------------------------------------------------------------------------

def _concert_view(db: Session, c: Concert) -> dict:
    return {"id": c.id, "title": c.title, "date": c.date.isoformat(), "start": hhmm(c.start_min),
            "duration": c.duration, "booked": c.booked, **publish.place_of(c.room),
            "program": [{"child_id": i.child_id, "child": i.child.name, "teacher_id": i.teacher_id,
                         "teacher": i.teacher.name, "piece": i.piece,
                         "photo_consent": i.child.photo_consent is True} for i in c.items],
            "clashing": [lesson_view(x) for x in concerts.clashing_lessons(db, c)]
            if not c.booked and c.items else []}


@router.get("/concerts")
def list_concerts(db: Session = DB) -> list:
    return [_concert_view(db, c) for c in db.scalars(select(Concert).order_by(Concert.date.desc()))]


@router.post("/concerts")
def add_concert(body: ConcertBody, db: Session = DB) -> dict:
    hall = db.scalar(select(Room).where(Room.is_hall).limit(1))
    if not hall:
        raise AppError("no_hall")
    item = Concert(title=body.title, date=body.date, start_min=body.start, duration=body.duration,
                   room_id=hall.id, room=hall)
    db.add(item)
    db.flush()
    return {"id": item.id}


@router.put("/concerts/{concert_id}/program")
def program(concert_id: str, body: list[ProgramItem], db: Session = DB) -> dict:
    item = timetable.get(db, Concert, concert_id)
    if item.booked and item.date < clock.today():
        raise AppError("in_the_past")
    item.items = [ConcertItem(position=n, child=timetable.get(db, Child, p.child_id),
                              teacher=timetable.get(db, Teacher, p.teacher_id), child_id=p.child_id,
                              teacher_id=p.teacher_id, piece=p.piece) for n, p in enumerate(body)]
    db.flush()
    cancelled = concerts.book(db, item) if item.booked else 0
    return {"cancelled": cancelled}


@router.post("/concerts/{concert_id}/book")
def book(concert_id: str, db: Session = DB) -> dict:
    return {"cancelled": concerts.book(db, timetable.get(db, Concert, concert_id))}


@router.post("/concerts/{concert_id}/unbook")
def unbook(concert_id: str, db: Session = DB) -> dict:
    """Frees the hall and the teachers. Lessons already cancelled stay cancelled: the office
    restores those that should take place."""
    timetable.lock(db)
    item = timetable.get(db, Concert, concert_id)
    if item.date < clock.today():
        raise AppError("in_the_past")
    item.booked = False
    return {}


@router.delete("/concerts/{concert_id}")
def remove_concert(concert_id: str, db: Session = DB) -> dict:
    item = timetable.get(db, Concert, concert_id)
    if item.booked:
        raise AppError("concert_booked")
    db.delete(item)
    return {}


# --- the summer course ----------------------------------------------------------------------

# It is cancelled a week before the start if too few booked, so there must be time to book.
SUMMER_NOTICE_DAYS = 8
SUMMER_PLACES = 12


class NewSummerCourse(BaseModel):
    start: date


@router.post("/summer-courses")
def add_summer_course(body: NewSummerCourse, db: Session = DB) -> dict:
    """Takes the hall. The director then sets the price in billing, which opens the booking."""
    timetable.lock(db)
    if (body.start - clock.today()).days < SUMMER_NOTICE_DAYS:
        raise AppError("summer_course_too_soon", days=SUMMER_NOTICE_DAYS)
    hall = db.scalar(select(Room).where(Room.is_hall).limit(1))
    if not hall:
        raise AppError("no_hall")
    if hall.capacity < SUMMER_PLACES:
        raise AppError("room_too_small", capacity=hall.capacity, needed=SUMMER_PLACES)
    item = SummerCourse(start_date=body.start, room_id=hall.id, room=hall)
    timetable.ensure_free(db, timetable.summer_busy(item))
    db.add(item)
    db.flush()
    publish.summer_course(db, item)
    return {"id": item.id}


# --- numbers -------------------------------------------------------------------------------

@router.get("/stats")
def numbers(term_id: str, db: Session = DB) -> dict:
    return stats.overview(db, timetable.get(db, Term, term_id))


@router.get("/summary")
def summary(db: Session = DB) -> dict:
    """What is waiting for the office."""
    def count(model, *where):
        return db.scalar(select(func.count()).select_from(model).where(*where))

    return {"new_applications": count(Application, Application.status == "new"),
            "waiting": count(Application, Application.status == "waiting"),
            "pending_offers": count(Offer, Offer.status == "pending"),
            "lessons_to_move": len(to_move(db))}
