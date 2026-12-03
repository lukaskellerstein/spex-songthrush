"""Joining the school: the public application, the waiting list, the trial lesson, the
offer of a place and the parent's answer."""

from datetime import date
from datetime import date as Day
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, StringConstraints, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from songthrush.common import auth, clock, events
from songthrush.common.db import get_db
from songthrush.common.fields import MESSAGE_REQUESTED, Clock, Email, Name, Phone
from songthrush.school import calendar, families, planning, timetable
from songthrush.school.models import (
    Application,
    Building,
    Family,
    FreedPlace,
    GroupCourse,
    Instrument,
    Room,
    SchoolYear,
    Staff,
    Student,
    WeeklyLesson,
)

router = APIRouter(prefix="/api/school")
public = APIRouter(prefix="/apply")  # no sign-in
office = APIRouter(dependencies=[Depends(auth.require("office"))])
mine = APIRouter(prefix="/my/offers")

Weekday = Annotated[int, Field(ge=0, le=6)]  # 0 is Monday
Free = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]


class Option(BaseModel):
    id: int
    name: str


class GroupOption(Option):
    min_age: int
    max_age: int


class Options(BaseModel):
    instruments: list[Option]
    groups: list[GroupOption]


class ApplicationData(BaseModel):
    parent_name: Name
    email: Email
    phone: Phone
    language: Literal["cs", "en"]
    child_name: Name
    birth_date: date
    instrument_id: int | None = None
    group_id: int | None = None
    days: list[Weekday] = Field(min_length=1, max_length=7)
    times: Free = ""
    plays: Free = ""
    notice_seen: Literal[True]  # the privacy notice was shown before sending

    @field_validator("birth_date")
    @classmethod
    def born(cls, value: date) -> date:
        if value > date.today():
            raise ValueError("born in the future")
        return value

    @model_validator(mode="after")
    def one_course(self) -> "ApplicationData":
        if (self.instrument_id is None) == (self.group_id is None):
            raise ValueError("an instrument or a group course")
        self.days = sorted(set(self.days))
        return self


class TrialData(BaseModel):
    date: Day
    start: Clock
    teacher_id: str
    room_id: int


class OfferData(BaseModel):
    year: int
    term: Literal[1, 2]
    weekday: Weekday
    start: Clock
    teacher_id: str
    room_id: int
    length_minutes: int | None = None  # of an individual lesson
    starts_on: date | None = None  # none: with the term, or today if it has begun


class TrialView(BaseModel):
    date: Day
    start: str
    teacher_id: str
    room_id: int


class OfferView(BaseModel):
    year: int
    term: int
    weekday: int
    start: str
    end: str
    teacher_id: str
    room_id: int
    starts_on: date


class StudentView(BaseModel):
    id: int
    name: str
    birth_date: date


class FamilyView(BaseModel):
    name: str
    email: str
    phone: str
    language: str


class ApplicationView(BaseModel):
    id: int
    status: str  # waiting, offered, accepted, declined
    applied_on: date
    instrument_id: int | None
    group_id: int | None
    course: str
    days: list[int]
    times: str
    plays: str
    student: StudentView
    family: FamilyView
    trial: TrialView | None
    offer: OfferView | None


class Waiting(BaseModel):
    id: int  # of the application
    student: str
    applied_on: date


class Freed(BaseModel):
    id: int
    year: int
    term: int
    weekday: int
    start: str
    teacher_id: str
    room_id: int


class WaitingList(BaseModel):
    instrument_id: int | None
    group_id: int | None
    course: str
    first: Waiting
    applications: list[Waiting]
    freed: list[Freed]  # places that became free


class MyOffer(BaseModel):
    id: int
    student: str
    course: str
    weekday: int
    start: str
    end: str
    teacher: str
    building: str
    room: str
    starts_on: date


def _course(db: Session, instrument_id: int | None, group_id: int | None) -> str:
    course: GroupCourse | Instrument | None
    if group_id is not None:
        course = db.get(GroupCourse, group_id)
    else:
        course = db.get(Instrument, instrument_id)
    if course is None:
        raise HTTPException(422, "invalid")
    return course.name


def _student(db: Session, application: Application) -> tuple[Student, Family]:
    student = db.get(Student, application.student_id)
    assert student is not None
    family = db.get(Family, student.family_id)
    assert family is not None
    return student, family


def _where(db: Session, teacher_id: str, room_id: int) -> tuple[str, str, str]:
    """The names of the teacher, the building and the room."""
    teacher, room = db.get(Staff, teacher_id), db.get(Room, room_id)
    assert teacher is not None and room is not None
    building = db.get(Building, room.building_id)
    assert building is not None
    return teacher.name, building.name, room.name


@public.get("")
def options(db: Session = Depends(get_db)) -> Options:
    instruments = db.scalars(select(Instrument).order_by(Instrument.name))
    groups = db.scalars(select(GroupCourse).order_by(GroupCourse.name))
    return Options(
        instruments=[Option.model_validate(i, from_attributes=True) for i in instruments],
        groups=[GroupOption.model_validate(g, from_attributes=True) for g in groups],
    )


def _child(db: Session, body: ApplicationData) -> Student:
    """The applicant's child: in the family of the email, or in a new family.

    Anyone can send an application, so it never changes what a family already holds.
    """
    email = body.email.lower()
    child = families.StudentData(name=body.child_name, birth_date=body.birth_date)
    family = db.scalar(select(Family).where(Family.email == email))
    if family is None:
        family = Family(account_id=families.new_account_id())
        data = families.FamilyData(
            email=email,
            name=body.parent_name,
            phone=body.phone,
            language=body.language,
            students=[child],
        )
        families.save_family(db, family, data)
        db.flush()
    for student in db.scalars(select(Student).where(Student.family_id == family.id)):
        same_name = student.name.casefold() == body.child_name.casefold()
        if same_name and student.birth_date == body.birth_date:
            return student
    student = Student(
        family_id=family.id, name=body.child_name, birth_date=body.birth_date, photo=False
    )
    db.add(student)
    db.flush()
    return student


@public.post("", status_code=202)
def apply(body: ApplicationData, db: Session = Depends(get_db)) -> None:
    _course(db, body.instrument_id, body.group_id)
    try:
        student = _child(db, body)
        open_already = db.scalar(
            select(Application.id).where(
                Application.student_id == student.id,
                Application.instrument_id == body.instrument_id,
                Application.group_id == body.group_id,
                Application.status.in_(planning.OPEN),
            )
        )
        if open_already is None:
            db.add(
                Application(
                    student_id=student.id,
                    instrument_id=body.instrument_id,
                    group_id=body.group_id,
                    days=body.days,
                    times=body.times,
                    plays=body.plays,
                    created_at=clock.now(),
                    status="waiting",
                )
            )
        db.commit()
    except IntegrityError as error:  # the same email at the same moment
        raise HTTPException(409, "try_again") from error


def _view(db: Session, row: Application) -> ApplicationView:
    student, family = _student(db, row)
    trial = offer = None
    if row.trial_date is not None:
        trial = TrialView(
            date=row.trial_date,
            start=row.trial_start,
            teacher_id=row.trial_teacher_id,
            room_id=row.trial_room_id,
        )
    if row.status in ("offered", "accepted"):
        offer = OfferView(
            year=row.offer_year,
            term=1 if row.offer_term == 1 else 2,
            weekday=row.offer_weekday,
            start=row.offer_start,
            end=row.offer_end,
            teacher_id=row.offer_teacher_id,
            room_id=row.offer_room_id,
            starts_on=row.offer_starts_on,
        )
    return ApplicationView(
        id=row.id,
        status=row.status,
        applied_on=planning.day_of(row.created_at),
        instrument_id=row.instrument_id,
        group_id=row.group_id,
        course=_course(db, row.instrument_id, row.group_id),
        days=row.days,
        times=row.times,
        plays=row.plays,
        student=StudentView.model_validate(student, from_attributes=True),
        family=FamilyView.model_validate(family, from_attributes=True),
        trial=trial,
        offer=offer,
    )


def _in_order(db: Session) -> list[Application]:
    return list(db.scalars(select(Application).order_by(Application.created_at, Application.id)))


@office.get("/applications")
def list_applications(db: Session = Depends(get_db)) -> list[ApplicationView]:
    return [_view(db, row) for row in _in_order(db)]


@office.get("/waiting")
def waiting_lists(db: Session = Depends(get_db)) -> list[WaitingList]:
    """One list for each instrument and group course that someone waits for."""
    queues: dict[tuple[int | None, int | None], list[Waiting]] = {}
    for row in _in_order(db):
        if row.status != "waiting":
            continue
        entry = Waiting(
            id=row.id, student=_student(db, row)[0].name, applied_on=planning.day_of(row.created_at)
        )
        queues.setdefault((row.instrument_id, row.group_id), []).append(entry)
    lists = []
    for (instrument_id, group_id), queue in queues.items():
        freed = db.scalars(
            select(FreedPlace)
            .where(FreedPlace.instrument_id == instrument_id, FreedPlace.group_id == group_id)
            .order_by(FreedPlace.id)
        )
        years = {y.year: y for y in db.scalars(select(SchoolYear))}
        lists.append(
            WaitingList(
                instrument_id=instrument_id,
                group_id=group_id,
                course=_course(db, instrument_id, group_id),
                first=queue[0],
                applications=queue,
                freed=[
                    Freed.model_validate(f, from_attributes=True)
                    for f in freed
                    if planning.term_span(years[f.year], f.term)[1] >= planning.today()
                ],
            )
        )
    return sorted(lists, key=lambda one: one.course)


@office.delete("/waiting/freed/{freed_id}", status_code=204)
def dismiss_freed(freed_id: int, db: Session = Depends(get_db)) -> None:
    row = db.get(FreedPlace, freed_id)
    if row is None:
        raise HTTPException(404, "not_found")
    db.delete(row)
    db.commit()


def _application(db: Session, application_id: int, status: str) -> Application:
    """The application, locked, if it has this status."""
    row = db.get(Application, application_id, with_for_update=True, populate_existing=True)
    if row is None:
        raise HTTPException(404, "not_found")
    if row.status != status:
        raise HTTPException(409, f"not_{status}")
    return row


def _tell(db: Session, kind: str, family: Family, data: dict[str, object]) -> None:
    message = {"kind": kind, "account_id": family.account_id, "data": data}
    events.publish(db, MESSAGE_REQUESTED, message)


@office.post("/applications/{application_id}/trial")
def invite(application_id: int, body: TrialData, db: Session = Depends(get_db)) -> ApplicationView:
    """Plan the free trial lesson, or move it, and email the parent."""
    year = next(
        (
            y
            for y in db.scalars(select(SchoolYear).order_by(SchoolYear.year))
            if body.date in calendar.teaching_days(y)
        ),
        None,
    )
    if year is not None:
        planning.lock_year(db, year.year)
    row = _application(db, application_id, "waiting")
    if body.date < planning.today():
        raise HTTPException(422, "past")
    if year is None:
        raise HTTPException(422, "no_teaching")
    slot = (body.date, body.start, body.teacher_id, body.room_id)
    if slot == (row.trial_date, row.trial_start, row.trial_teacher_id, row.trial_room_id):
        return _view(db, row)  # nothing new to tell
    end = planning.check_trial(db, year, row, body.date, body.start, body.teacher_id, body.room_id)
    row.trial_date, row.trial_start, row.trial_end = body.date, body.start, end
    row.trial_teacher_id, row.trial_room_id = body.teacher_id, body.room_id
    student, family = _student(db, row)
    teacher, building, room = _where(db, body.teacher_id, body.room_id)
    _tell(
        db,
        "trial_invitation",
        family,
        {
            "student": student.name,
            "date": body.date.isoformat(),
            "time": body.start,
            "place": f"{building}, {room}",
            "teacher": teacher,
        },
    )
    db.commit()
    return _view(db, row)


@office.post("/applications/{application_id}/offer")
def make_offer(
    application_id: int, body: OfferData, db: Session = Depends(get_db)
) -> ApplicationView:
    """Hold a place that passes the timetable rules, and email the parent."""
    year = planning.lock_year(db, body.year)
    row = _application(db, application_id, "waiting")
    if year is None:
        raise HTTPException(422, "invalid")
    first, last = planning.term_span(year, body.term)
    starts_on = max(body.starts_on or first, first, planning.today())
    if starts_on > last:
        raise HTTPException(422, "bad_start")

    weekly = WeeklyLesson(
        year=body.year,
        term=body.term,
        weekday=body.weekday,
        start=body.start,
        teacher_id=body.teacher_id,
        room_id=body.room_id,
        instrument_id=row.instrument_id,
        group_id=row.group_id,
    )
    students = [row.student_id]
    meeting = planning.meeting_like(db, weekly)
    if meeting is not None:  # a group that already meets then: the student joins it
        weekly.id = meeting.id
        present = [place.student_id for place in planning.places_of(db, meeting.id)]
        if row.student_id in present:
            raise HTTPException(409, "student_busy")
        students += present
    since = starts_on if row.instrument_id is not None else planning.today()
    length = body.length_minutes if row.instrument_id is not None else None
    planning.check(db, weekly, students, length, since=since, application_id=row.id)

    row.status = "offered"
    row.offer_year, row.offer_term, row.offer_weekday = body.year, body.term, body.weekday
    row.offer_start, row.offer_end = weekly.start, weekly.end
    row.offer_teacher_id, row.offer_room_id = body.teacher_id, body.room_id
    row.offer_starts_on = starts_on
    planning.take_freed(db, weekly)
    student, family = _student(db, row)
    teacher, building, room = _where(db, body.teacher_id, body.room_id)
    _tell(
        db,
        "place_offer",
        family,
        {
            "student": student.name,
            "course": _course(db, row.instrument_id, row.group_id),
            "weekday": body.weekday,
            "time": body.start,
            "place": f"{building}, {room}",
            "teacher": teacher,
        },
    )
    db.commit()
    return _view(db, row)


def _release(db: Session, row: Application, status: str) -> None:
    """End an offer that was not accepted: its place is free again."""
    planning.free(db, planning.held_slot(row))
    row.status = status


@office.post("/applications/{application_id}/withdraw")
def withdraw(application_id: int, db: Session = Depends(get_db)) -> ApplicationView:
    row = _application(db, application_id, "offered")
    _release(db, row, "waiting")
    db.commit()
    return _view(db, row)


@office.post("/applications/{application_id}/reopen")
def reopen(application_id: int, db: Session = Depends(get_db)) -> ApplicationView:
    row = _application(db, application_id, "declined")
    row.status = "waiting"
    db.commit()
    return _view(db, row)


def _own_offers(principal: auth.Principal):
    return (
        select(Application)
        .join(Student, Student.id == Application.student_id)
        .join(Family, Family.id == Student.family_id)
        .where(Family.account_id == principal.id)
    )


@mine.get("")
def my_offers(
    principal: auth.Principal = Depends(auth.require("parent")), db: Session = Depends(get_db)
) -> list[MyOffer]:
    query = _own_offers(principal).where(Application.status == "offered")
    offers = []
    for row in db.scalars(query.order_by(Application.id)):
        teacher, building, room = _where(db, row.offer_teacher_id, row.offer_room_id)
        offers.append(
            MyOffer(
                id=row.id,
                student=_student(db, row)[0].name,
                course=_course(db, row.instrument_id, row.group_id),
                weekday=row.offer_weekday,
                start=row.offer_start,
                end=row.offer_end,
                teacher=teacher,
                building=building,
                room=room,
                starts_on=row.offer_starts_on,
            )
        )
    return offers


def _own_offer(db: Session, principal: auth.Principal, application_id: int) -> Application:
    found = db.scalar(_own_offers(principal).where(Application.id == application_id))
    if found is None:
        raise HTTPException(404, "not_found")
    if found.offer_year is not None:
        planning.lock_year(db, found.offer_year)
    return _application(db, application_id, "offered")


@mine.post("/{application_id}/accept", status_code=204)
def accept(
    application_id: int,
    principal: auth.Principal = Depends(auth.require("parent")),
    db: Session = Depends(get_db),
) -> Response:
    """Put the student in the timetable, from the start date of the offer."""
    row = _own_offer(db, principal, application_id)
    year = db.get(SchoolYear, row.offer_year)
    assert year is not None
    # Never in the past, also when the answer comes late.
    starts_on = max(row.offer_starts_on, planning.today())
    if starts_on > planning.term_span(year, row.offer_term)[1]:
        raise HTTPException(409, "bad_start")
    slot = planning.held_slot(row)
    row.status = "accepted"  # no longer a hold, so it does not clash with itself
    db.flush()

    meeting = planning.meeting_like(db, slot)
    students = []
    if meeting is not None:
        students = [
            timetable.PlaceData(student_id=p.student_id)
            for p in planning.places_of(db, meeting.id)
            if p.student_id != row.student_id  # the office may have added them by hand
        ]
    students.append(timetable.PlaceData(student_id=row.student_id, starts_on=starts_on))
    individual = row.instrument_id is not None
    length = planning.minutes(row.offer_end) - planning.minutes(row.offer_start)
    data = timetable.WeeklyData(
        year=row.offer_year,
        term=1 if row.offer_term == 1 else 2,
        weekday=row.offer_weekday,
        start=row.offer_start,
        teacher_id=row.offer_teacher_id,
        room_id=row.offer_room_id,
        instrument_id=row.instrument_id,
        length_minutes=length if individual else None,
        group_id=row.group_id,
        students=students,
    )
    timetable.save(db, meeting or WeeklyLesson(), data)
    _, family = _student(db, row)
    if family.left_on is not None:  # a family that comes back
        family.left_on = None
    db.commit()
    return Response(status_code=204)


@mine.post("/{application_id}/decline", status_code=204)
def decline(
    application_id: int,
    principal: auth.Principal = Depends(auth.require("parent")),
    db: Session = Depends(get_db),
) -> Response:
    _release(db, _own_offer(db, principal, application_id), "declined")
    db.commit()
    return Response(status_code=204)


router.include_router(public)
router.include_router(office)
router.include_router(mine)
