"""The office's side of joining: applications, trials, offers, groups, families."""

import unicodedata
import uuid
from collections import defaultdict
from datetime import date

from fastapi import APIRouter
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select

from songthrush_common import clock, outbox
from songthrush_common.db import SessionDep
from songthrush_common.errors import ApiError

from . import joining, lessons, placement, reenrolment, rules, timetable
from .api import Office, Weekday, WallClock, _found
from .forms import BirthDate, ChildBody, Contacts, PersonName, Wishes
from .models import (
    Application,
    ClassGroup,
    Confirmation,
    Course,
    Enrolment,
    Family,
    Offer,
    Room,
    SchoolBreak,
    SchoolYear,
    Student,
    Term,
    Trial,
)

router = APIRouter()


class TrialBody(BaseModel):
    date: date
    start: WallClock
    minutes: int = Field(ge=1, le=600)
    teacher_id: uuid.UUID
    room_id: uuid.UUID


class OfferBody(BaseModel):
    """A group slot, or a course with its own teacher, room and weekly time."""

    start_date: date
    group_id: uuid.UUID | None = None
    course_id: uuid.UUID | None = None
    teacher_id: uuid.UUID | None = None
    room_id: uuid.UUID | None = None
    weekday: Weekday | None = None
    start: WallClock | None = None

    @model_validator(mode="after")
    def _one_kind(self):
        own = (self.course_id, self.teacher_id, self.room_id, self.weekday, self.start)
        if self.group_id is None:
            if any(value is None for value in own):
                raise ValueError("course, teacher, room, weekday and start are required")
        elif any(value is not None for value in own):
            raise ValueError("a group slot already has its course, teacher, room and time")
        return self


class GroupSlotBody(BaseModel):
    course_id: uuid.UUID
    term_id: uuid.UUID
    teacher_id: uuid.UUID
    room_id: uuid.UUID
    weekday: Weekday
    start: WallClock


class FamilyBody(Contacts):
    name: PersonName | None = None  # a new family: the parent's name


class FamilyChange(Contacts):
    name: PersonName


class NewChild(BaseModel):
    name: PersonName
    birth_date: BirthDate
    adult_self: bool = False
    photo_consent: bool = False


class NewApplication(Wishes):
    student_id: uuid.UUID


def _one(session, application: Application) -> dict:
    return joining.application_rows(session, [application])[0]


def _course_name(session, application: Application, family: Family, course=None) -> str:
    if course is None and application.course_id:
        course = session.get(Course, application.course_id)
    return joining.course_name(course, application.instrument, family.language)


# --- applications ------------------------------------------------------------------------


@router.get("/applications", dependencies=Office)
def list_applications(session: SessionDep):
    query = (
        select(Application)
        .join(Student, Student.id == Application.student_id)
        .join(Family, Family.id == Student.family_id)
        .where(Family.erased_at.is_(None))
        .order_by(Application.created_at, Application.id)
    )
    applications = session.scalars(query).all()
    return joining.application_rows(session, applications)


@router.post("/applications/{application_id}/trial", status_code=201, dependencies=Office)
def invite_to_trial(application_id: uuid.UUID, body: TrialBody, session: SessionDep):
    """A new invitation replaces the old one. It costs nothing."""
    application = joining.locked_application(session, application_id)
    joining.must_be(application, "new", "waiting")
    family = joining.family_of(session, application)
    joining.must_be_active(family)
    if joining.starts_at(body.date, body.start) <= clock.now():
        raise ApiError(422, "date_in_past", "The trial would be in the past")
    in_break = session.scalar(
        select(SchoolBreak.id)
        .where(SchoolBreak.starts_on <= body.date, SchoolBreak.ends_on >= body.date)
        .limit(1)
    )
    if in_break or body.date in rules.public_holidays(body.date.year):
        raise ApiError(422, "not_teaching_day", "A holiday or a school break")

    course = session.get(Course, application.course_id) if application.course_id else None
    needs = (
        timetable.Needs("group", None, course.size_limit)
        if course
        else timetable.Needs("individual", application.instrument, None)
    )
    teacher, room = timetable.place(
        session,
        needs,
        teacher_id=body.teacher_id,
        room_id=body.room_id,
        start=body.start,
        minutes=body.minutes,
        dates=[body.date],
        course_id=application.course_id,
        student_ids=[application.student_id],
        trial=True,
        replaces_trials_of=application.id,
    )
    if course is not None:
        _check_trial_seat(session, application, course, body)
    # Every earlier invitation still ahead is replaced.
    joining.cancel_future_trials(session, application.id)
    trial = Trial(
        application_id=application.id,
        date=body.date,
        starts_at=body.start,
        minutes=body.minutes,
        teacher_id=teacher.id,
        room_id=room.id,
        cancelled=False,
    )
    session.add(trial)
    session.flush()
    place = joining.place_row(session, teacher.id, room.id)
    outbox.publish(
        session,
        "school.trial_invited",
        {
            "trial_id": trial.id,
            "family_id": family.id,
            "student_name": session.get(Student, application.student_id).name,
            "course_name": _course_name(session, application, family),
            "teacher_name": teacher.name,
            "starts_at": joining.starts_at(body.date, body.start).isoformat(),
            "minutes": body.minutes,
            "room": place["room"],
            "building": place["building"],
        },
    )
    return _one(session, application)


def _check_trial_seat(session, application: Application, course, body: TrialBody) -> None:
    """A trial that joins a group needs a seat: those taken that day and the other trials
    of that date stay below the size limit and the room's capacity."""
    group_id = timetable.joined_group(
        timetable.group_shapes(session),
        course.id,
        body.date,
        body.start,
        timetable.end_time(body.start, body.minutes),
        body.teacher_id,
        body.room_id,
    )
    if group_id is None:
        return
    others = session.scalar(
        select(func.count(Trial.id))
        .join(Application, Application.id == Trial.application_id)
        .where(
            Trial.cancelled.is_(False),
            Trial.application_id != application.id,
            Trial.date == body.date,
            Trial.starts_at == body.start,
            Trial.minutes == body.minutes,
            Trial.teacher_id == body.teacher_id,
            Trial.room_id == body.room_id,
            Application.course_id == course.id,
        )
    )
    limit = min(course.size_limit, session.get(Room, body.room_id).capacity)
    if joining.seats_taken(session, group_id, on=body.date) + others >= limit:
        raise ApiError(409, "group_full", "The group is full")


def _offer_term(session, start_date: date) -> Term:
    """The first term, of any year, that ends on or after the start date."""
    if start_date < clock.today():
        raise ApiError(422, "start_date_invalid", "The start date is in the past")
    term = session.scalar(
        select(Term).where(Term.ends_on >= start_date).order_by(Term.ends_on).limit(1)
    )
    if term is None:
        raise ApiError(422, "start_date_invalid", "No term on or after the start date")
    return term


def _lesson_dates(session, term: Term, weekday: int, since: date) -> list[date]:
    dates = timetable.weekly_dates(session, term, weekday, since)
    if not dates:
        raise ApiError(422, "start_date_invalid", "No lesson date left in the term")
    return dates


def _mismatch() -> ApiError:
    return ApiError(422, "course_mismatch", "This is not what was applied for")


@router.post("/applications/{application_id}/offer", status_code=201, dependencies=Office)
def offer_place(application_id: uuid.UUID, body: OfferBody, session: SessionDep):
    """The open offer holds the slot until it is accepted, declined or withdrawn (A17)."""
    application = joining.locked_application(session, application_id)
    joining.must_be(application, "new", "waiting")
    family = joining.family_of(session, application)
    joining.must_be_active(family)
    student = session.get(Student, application.student_id)

    group = None
    if body.group_id is not None:
        group = _found(session, ClassGroup, body.group_id, "group_not_found")
        course = session.get(Course, group.course_id)
        if application.course_id != course.id:
            raise _mismatch()
        weekday, start, minutes = group.weekday, group.starts_at, group.minutes
        teacher_id, room_id = group.teacher_id, group.room_id
    else:
        course = _found(session, Course, body.course_id, "course_not_found")
        if course.kind != "individual" or course.instrument != application.instrument:
            raise _mismatch()
        weekday, start, minutes = body.weekday, body.start, course.minutes
        teacher_id, room_id = body.teacher_id, body.room_id

    term = _offer_term(session, body.start_date)
    if group is not None:
        # The group's time shown applies from its latest change on.
        changed = [until for until, _ in timetable.past_slots(session, group_id=group.id)]
        if changed and body.start_date < max(changed):
            raise ApiError(422, "start_date_invalid", "The group's time changes later")
    if group is not None and term.id != group.term_id:
        raise ApiError(422, "start_date_invalid", "The start date is not in the group's term")
    dates = _lesson_dates(session, term, weekday, body.start_date)

    if group is not None:
        age = rules.age_on(student.birth_date, body.start_date)
        if not rules.age_allowed(age, course.min_age, course.max_age):
            raise ApiError(422, "age_not_allowed", "Outside the group's age range")
        if course.size_limit is not None and (
            joining.seats_taken(session, group.id) >= course.size_limit
        ):
            raise ApiError(409, "group_full", "The group is full")

    teacher, room = timetable.place(
        session,
        timetable.Needs(course.kind, course.instrument, course.size_limit),
        teacher_id=teacher_id,
        room_id=room_id,
        start=start,
        minutes=minutes,
        dates=dates,
        course_id=course.id,
        student_ids=[student.id],
        group_id=group.id if group else None,
    )
    offer = Offer(
        application_id=application.id,
        course_id=course.id,
        term_id=term.id,
        group_id=group.id if group else None,
        teacher_id=teacher.id,
        room_id=room.id,
        weekday=weekday,
        starts_at=start,
        minutes=minutes,
        start_date=body.start_date,
        status="open",
        was_waiting=application.status == "waiting",
    )
    session.add(offer)
    application.status = "offered"
    session.flush()
    place = joining.place_row(session, teacher.id, room.id)
    outbox.publish(
        session,
        "school.place_offered",
        {
            "offer_id": offer.id,
            "family_id": family.id,
            "student_name": student.name,
            "course_name": _course_name(session, application, family, course),
            "teacher_name": teacher.name,
            "weekday": weekday,
            "time": start.strftime("%H:%M"),
            "start_date": body.start_date,
            "room": place["room"],
            "building": place["building"],
        },
    )
    return _one(session, application)


@router.post("/applications/{application_id}/queue", dependencies=Office)
def queue(application_id: uuid.UUID, session: SessionDep):
    application = joining.locked_application(session, application_id)
    joining.must_be(application, "new", "closed")
    joining.must_be_active(joining.family_of(session, application))
    application.status = "waiting"
    session.flush()
    return _one(session, application)


@router.post("/applications/{application_id}/close", dependencies=Office)
def close_application(application_id: uuid.UUID, session: SessionDep):
    """An open offer is withdrawn first, not closed over."""
    application = joining.locked_application(session, application_id)
    joining.must_be(application, "new", "waiting")
    joining.close(session, application)
    return _one(session, application)


@router.post("/offers/{offer_id}/withdraw", dependencies=Office)
def withdraw_offer(offer_id: uuid.UUID, session: SessionDep):
    timetable.lock(session)
    offer = _found(session, Offer, offer_id, "offer_not_found")
    if offer.status != "open":
        raise ApiError(409, "offer_closed", "The offer is no longer open")
    joining.withdraw(session, offer)
    return _one(session, session.get(Application, offer.application_id))


# --- group slots and the waiting list ----------------------------------------------------


def _year_names(session) -> dict[uuid.UUID, str]:
    return dict(session.execute(select(SchoolYear.id, SchoolYear.name)).all())


def _groups(session, current_only: bool = False) -> list[dict]:
    query = (
        select(ClassGroup)
        .join(Term, Term.id == ClassGroup.term_id)
        .join(Course, Course.id == ClassGroup.course_id)
        .order_by(Term.starts_on, Course.position, ClassGroup.weekday, ClassGroup.starts_at)
    )
    if current_only:
        query = query.where(Term.ends_on >= clock.today())
    years = _year_names(session)
    return [joining.group_row(session, group, years) for group in session.scalars(query)]


@router.get("/groups", dependencies=Office)
def list_groups(session: SessionDep):
    return _groups(session)


@router.post("/groups", status_code=201, dependencies=Office)
def create_group(body: GroupSlotBody, session: SessionDep):
    """Holds the teacher and the room for the lesson dates left in the term."""
    timetable.lock(session)
    course = joining.group_course(session, body.course_id)
    term = _found(session, Term, body.term_id, "term_not_found")
    dates = _lesson_dates(session, term, body.weekday, clock.today())
    group_id = uuid.uuid4()
    teacher, room = timetable.place(
        session,
        timetable.Needs(course.kind, course.instrument, course.size_limit),
        teacher_id=body.teacher_id,
        room_id=body.room_id,
        start=body.start,
        minutes=course.minutes,
        dates=dates,
        course_id=course.id,
        group_id=group_id,
        new_group=True,
    )
    group = ClassGroup(
        id=group_id,
        course_id=course.id,
        term_id=term.id,
        teacher_id=teacher.id,
        room_id=room.id,
        weekday=body.weekday,
        starts_at=body.start,
        minutes=course.minutes,
    )
    session.add(group)
    session.flush()
    return joining.group_row(session, group, _year_names(session))


@router.delete("/groups/{group_id}", status_code=204, dependencies=Office)
def delete_group(group_id: uuid.UUID, session: SessionDep):
    """Only a slot that no offer or enrolment ever referred to, and none is held in."""
    timetable.lock(session)
    group = _found(session, ClassGroup, group_id, "group_not_found")
    in_use = ApiError(409, "group_in_use", "The group has offers or enrolments")
    for model in (Offer, Enrolment):
        if session.scalar(select(model.id).where(model.group_id == group.id).limit(1)):
            raise in_use
    for confirmation in session.scalars(
        select(Confirmation).where(Confirmation.group_id == group.id)
    ):
        if reenrolment.status_of(session, confirmation) == "pending":
            raise in_use
        confirmation.group_id = None
    session.flush()
    session.delete(group)


class ChangeBody(BaseModel):
    """Another teacher, room or weekly time from a date."""

    since: date = Field(alias="from")
    teacher_id: uuid.UUID
    room_id: uuid.UUID
    weekday: Weekday
    start: WallClock

    def change(self) -> placement.Change:
        return placement.Change(
            self.since, self.teacher_id, self.room_id, self.weekday, self.start
        )


class EndBody(BaseModel):
    since: date = Field(alias="from")


@router.post("/groups/{group_id}/change", dependencies=Office)
def change_group(group_id: uuid.UUID, body: ChangeBody, session: SessionDep):
    """The group and every member move; the answer says from which day."""
    effective = placement.change_group(session, group_id, body.change())
    group = session.get(ClassGroup, group_id)
    return {"from": effective, "group": joining.group_row(session, group, _year_names(session))}


@router.post("/enrolments/{enrolment_id}/change", dependencies=Office)
def change_enrolment(enrolment_id: uuid.UUID, body: ChangeBody, session: SessionDep):
    effective = placement.change_enrolment(session, enrolment_id, body.change())
    enrolment = session.get(Enrolment, enrolment_id)
    return {"from": effective, "enrolment": joining.weekly_row(session, enrolment)}


@router.post("/enrolments/{enrolment_id}/end", dependencies=Office)
def end_enrolment(enrolment_id: uuid.UUID, body: EndBody, session: SessionDep):
    since = placement.end_enrolment(session, enrolment_id, body.since)
    enrolment = session.get(Enrolment, enrolment_id)
    return {"end_date": since, "enrolment": joining.weekly_row(session, enrolment)}


@router.get("/attention", dependencies=Office)
def attention(session: SessionDep):
    """Lessons of teachers who no longer teach, and dates that clashed."""
    return placement.attention(session)


@router.get("/waiting-lists", dependencies=Office)
def waiting_lists(session: SessionDep):
    """Per instrument or group course, first come first served by application time."""
    waiting = session.scalars(
        select(Application)
        .where(Application.status == "waiting")
        .order_by(Application.created_at, Application.id)
    ).all()
    lists: dict[tuple, list[dict]] = defaultdict(list)
    for row in joining.application_rows(session, waiting):
        key = (row["instrument"], row["course"]["id"] if row["course"] else None)
        lists[key].append(row)
    groups = _groups(session, current_only=True)
    courses = session.scalars(
        select(Course).where(Course.kind == "group").order_by(Course.position)
    )
    keys = [(instrument, None) for instrument in rules.INSTRUMENTS]
    keys += [(None, str(course.id)) for course in courses]
    briefs = {str(c.id): joining.course_brief(c) for c in session.scalars(select(Course))}
    result = []
    for instrument, course_id in keys:
        entries = lists.get((instrument, course_id), [])
        slots = [g for g in groups if g["course"]["id"] == course_id]
        if entries or slots:
            result.append(
                {
                    "instrument": instrument,
                    "course": briefs[course_id] if course_id else None,
                    "entries": [{**row, "first": i == 0} for i, row in enumerate(entries)],
                    "groups": slots,
                }
            )
    return result


# --- families ----------------------------------------------------------------------------


def _plain(value: str) -> str:
    """Without case and accents, so that "novakova" finds "Nováková"."""
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


@router.get("/families", dependencies=Office)
def search_families(session: SessionDep, q: str = ""):
    """By family, parent or child name, email or phone; everything without `q`."""
    students: dict[uuid.UUID, list[str]] = defaultdict(list)
    for family_id, name in session.execute(
        select(Student.family_id, Student.name).order_by(Student.created_at, Student.name)
    ):
        students[family_id].append(name)
    wanted = _plain(q.strip())
    found = []
    query = select(Family).where(Family.erased_at.is_(None)).order_by(Family.name, Family.email)
    for family in session.scalars(query):
        texts = [family.name, family.parent_name, family.email, family.phone, *students[family.id]]
        if any(wanted in _plain(text) for text in texts):
            found.append({**joining.family_row(family), "students": students[family.id]})
    return found


def _family(session, family_id: uuid.UUID, lock: bool = False) -> Family:
    """An erased family is gone: it is not read, changed or returned."""
    family = _found(session, Family, family_id, "family_not_found", lock=lock)
    if family.erased_at is not None:
        raise ApiError(404, "family_not_found", "No such family")
    return family


@router.get("/families/{family_id}", dependencies=Office)
def get_family(family_id: uuid.UUID, session: SessionDep):
    return joining.family_detail(session, _family(session, family_id))


@router.post("/families", status_code=201, dependencies=Office)
def add_family(body: FamilyBody, session: SessionDep):
    joining.lock_email(session, body.email)
    if joining.family_by_email(session, body.email):
        raise joining.email_taken()
    family = joining.create_family(session, body, body.name)
    return joining.family_detail(session, family)


@router.put("/families/{family_id}", dependencies=Office)
def change_family(family_id: uuid.UUID, body: FamilyChange, session: SessionDep):
    timetable.lock(session)
    family = _family(session, family_id, lock=True)
    joining.change_family(session, family, body.model_dump())
    lessons.sync_family(session, family.id)
    return joining.family_detail(session, family)


@router.post("/families/{family_id}/students", status_code=201, dependencies=Office)
def add_child(family_id: uuid.UUID, body: NewChild, session: SessionDep):
    family = _family(session, family_id, lock=True)
    joining.must_be_active(family)
    student = Student(family_id=family.id, **body.model_dump())
    session.add(student)
    session.flush()
    return joining.student_row(student)


@router.put("/students/{student_id}", dependencies=Office)
def change_student(student_id: uuid.UUID, body: ChildBody, session: SessionDep):
    timetable.lock(session)  # before the row: lesson events carry the name
    student = _found(session, Student, student_id, "student_not_found", lock=True)
    if lessons.erased(session, student.id):
        raise ApiError(404, "student_not_found", "No such child")
    for field, value in body.model_dump().items():
        setattr(student, field, value)
    session.flush()
    lessons.sync_family(session, student.family_id)
    return joining.student_row(student)


@router.post("/families/{family_id}/applications", status_code=201, dependencies=Office)
def add_application(family_id: uuid.UUID, body: NewApplication, session: SessionDep):
    timetable.lock(session)  # so that marking the family left cannot pass it by
    family = _family(session, family_id)
    joining.must_be_active(family)
    student = session.get(Student, body.student_id)
    if student is None or student.family_id != family.id:
        raise ApiError(404, "student_not_found", "No such child in this family")
    return _one(session, joining.add_application(session, student, body))


@router.post("/families/{family_id}/left", dependencies=Office)
def mark_left(family_id: uuid.UUID, session: SessionDep):
    """Withdraws open offers, closes open applications, ends enrolments, cancels trials.

    Each ended enrolment gets the first day without lessons as its end date: today, or
    tomorrow if today's lesson has started; an earlier one it already has stays. What was
    had before that day can still be invoiced.

    Unmarked lessons still ahead go with the enrolments, make-up bookings are cancelled
    and pending re-enrolments declined (`lessons.sync`).
    """
    timetable.lock(session)
    family = _family(session, family_id, lock=True)
    if family.status != "left":
        for application in joining.applications_of(session, family.id):
            if offer := joining.open_offer(session, application.id):
                joining.withdraw(session, offer)
            if application.status in joining.OPEN_STATUSES:
                joining.close(session, application)
            joining.cancel_future_trials(session, application.id)
            for enrolment in session.scalars(
                select(Enrolment).where(
                    Enrolment.application_id == application.id, Enrolment.status == "active"
                )
            ):
                enrolment.status = "ended"
                since = placement.first_day_without(session, enrolment, clock.today())
                if enrolment.end_date is None or enrolment.end_date > since:
                    enrolment.end_date = since
        # First: `sync` withdraws what an end date would otherwise keep.
        joining.change_family(session, family, {"status": "left", "left_at": clock.now()})
        lessons.sync_family(session, family.id)
    return joining.family_detail(session, family)


@router.post("/families/{family_id}/return", dependencies=Office)
def mark_returned(family_id: uuid.UUID, session: SessionDep):
    timetable.lock(session)
    family = _family(session, family_id, lock=True)
    joining.change_family(session, family, {"status": "active", "left_at": None})
    return joining.family_detail(session, family)
