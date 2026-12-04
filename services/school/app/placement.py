"""Changing or ending a placement, and what the office should look at.

A change keeps the enrolment: the weekly time before the effective date goes to
`past_slots`, lessons ahead move within their week by updating their rows (so marks,
notes, excuses and make-up sources stay), and billing keeps counting on the weekday it
billed (`billing_weekday`). Everything here that writes holds `timetable.lock`.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from songthrush_common import clock, outbox
from songthrush_common.errors import ApiError

from . import joining, lesson_rules, lessons, reenrolment, timetable
from .lesson_rules import Slot, week_of
from .models import (
    Application,
    ClassGroup,
    Confirmation,
    Course,
    Enrolment,
    Family,
    Lesson,
    LessonClash,
    LessonStudent,
    Offer,
    PastSlot,
    Room,
    Student,
    Teacher,
    Term,
    Trial,
)


@dataclass(frozen=True)
class Change:
    """A new weekly time, asked for from `since`."""

    since: date
    teacher_id: uuid.UUID
    room_id: uuid.UUID
    weekday: int
    start: time


def _date_invalid() -> ApiError:
    return ApiError(422, "change_date_invalid", "Not a date from today to the term's end")


def _enrolment(session: Session, enrolment_id: uuid.UUID) -> Enrolment:
    """An active enrolment of a family that is still here."""
    enrolment = session.get(Enrolment, enrolment_id)
    if enrolment is None or lessons.erased(session, enrolment.student_id):
        raise ApiError(404, "enrolment_not_found", "No such enrolment")
    if enrolment.status != "active":
        raise ApiError(409, "enrolment_ended", "The enrolment has ended")
    joining.must_be_active(_family_of(session, enrolment))
    return enrolment


def _family_of(session: Session, enrolment: Enrolment) -> Family:
    return session.get(Family, session.get(Student, enrolment.student_id).family_id)


def _check_since(session: Session, since: date, term: Term) -> None:
    if not clock.today() <= since <= term.ends_on:
        raise _date_invalid()
    lessons.check_open(session, since)


def _movable(lesson: Lesson, effective: date, locked: set[str]) -> bool:
    return (
        lesson.status == "scheduled"
        and lesson.date >= effective
        and not lessons.has_started(lesson)
        and lesson_rules.month_of(lesson.date) not in locked
    )


def _plan(
    session: Session, term: Term, owner: Enrolment | ClassGroup, change: Change, since: date
) -> tuple[date, Slot, Slot]:
    """(effective date, the slot in force before it, the new slot)."""
    past, current = timetable.history_of(session, owner)
    new = Slot(change.teacher_id, change.room_id, change.weekday, change.start)
    old = lesson_rules.slot_on(since, past, current)
    effective = lesson_rules.effective_date(since, old, new, clock.now())
    if new == current and new == lesson_rules.slot_on(effective, past, current):
        raise ApiError(409, "nothing_changes", "This is the weekly time already")
    if effective > term.ends_on:
        raise ApiError(409, "no_lessons_left", "No lesson left in the term")
    lessons.check_open(session, effective)
    in_force = lesson_rules.slot_on(effective - timedelta(days=1), past, current)
    return effective, in_force, new


def _split(
    session: Session, owner, effective: date
) -> tuple[list[Lesson], list[Lesson]]:
    """The owner's regular lessons that move, and those that stay as they are."""
    locked = lessons.locked_months(session)
    rows = session.scalars(
        select(Lesson).where(owner, Lesson.origin == "regular").order_by(Lesson.date)
    ).all()
    movable = [lesson for lesson in rows if _movable(lesson, effective, locked)]
    return movable, [lesson for lesson in rows if lesson not in movable]


def _new_dates(
    session: Session, term: Term, new: Slot, first: date, staying: Sequence[Lesson]
) -> list[date]:
    """The new weekly time's dates from `first`, in weeks that no staying lesson takes."""
    taken = {week_of(lesson.date) for lesson in staying}
    dates = [
        day
        for day in timetable.weekly_dates(session, term, new.weekday, first)
        if week_of(day) not in taken
    ]
    if not dates:
        raise ApiError(409, "no_lessons_left", "No lesson left to change")
    return dates


def _move_rows(
    session: Session, movable: Sequence[Lesson], dates: Sequence[date], new: Slot
) -> list[Lesson]:
    """Each lesson to the new time of its week; a week without a date loses an untouched
    lesson and keeps one with an excuse, a note or a booking. The lessons moved."""
    by_week = {week_of(day): day for day in dates}
    moved = []
    for lesson in movable:
        if week_of(lesson.date) in by_week:
            moved.append(lesson)
            continue
        entries = lessons.students_of(session, lesson.id)
        untouched = all(entry.mark is None and not entry.note for entry in entries)
        if untouched and lessons.booking_of(session, lesson.id) is None:
            for entry in entries:
                session.delete(entry)
            session.flush()
            session.delete(lesson)
    session.flush()
    for lesson in moved:
        lesson.date = by_week[week_of(lesson.date)]
        lesson.starts_at = new.start
        lesson.teacher_id = new.teacher_id
        lesson.room_id = new.room_id
        session.flush()
    return moved


def _record(session: Session, effective: date, in_force: Slot, **owner) -> None:
    """The slot that applied until `effective`; later history is replaced."""
    ((column, key),) = owner.items()
    for row in session.scalars(
        select(PastSlot).where(getattr(PastSlot, column) == key, PastSlot.until >= effective)
    ):
        session.delete(row)
    session.add(
        PastSlot(
            until=effective,
            teacher_id=in_force.teacher_id,
            room_id=in_force.room_id,
            weekday=in_force.weekday,
            starts_at=in_force.start,
            **owner,
        )
    )
    session.flush()


def _set_slot(row: Enrolment | ClassGroup, new: Slot) -> None:
    row.teacher_id, row.room_id = new.teacher_id, new.room_id
    row.weekday, row.starts_at = new.weekday, new.start


def _change_enrolment_row(enrolment: Enrolment, new: Slot) -> None:
    if enrolment.billing_weekday is None:
        enrolment.billing_weekday = enrolment.weekday
    _set_slot(enrolment, new)


def _pending(session: Session, enrolment_ids: Sequence[uuid.UUID]) -> list[Confirmation]:
    rows = session.scalars(
        select(Confirmation).where(
            Confirmation.enrolment_id.in_(enrolment_ids), Confirmation.status == "pending"
        )
    )
    return [row for row in rows if reenrolment.status_of(session, row) == "pending"]


def _check_pending_still_fit(session: Session, before: dict) -> None:
    """Refuse a change that takes away a next-term place that could be confirmed."""
    session.flush()
    for confirmation, problem in before.items():
        if problem is None:
            reenrolment.check(session, confirmation)


def _cancel_orphaned_bookings(
    session: Session, enrolment: Enrolment, effective: date, new: Slot
) -> None:
    """Make-up bookings from the change with an old teacher who no longer teaches."""
    locked = lessons.locked_months(session)
    rows = session.scalars(
        select(Lesson)
        .join(LessonStudent, LessonStudent.lesson_id == Lesson.id)
        .join(Teacher, Teacher.id == Lesson.teacher_id)
        .where(
            LessonStudent.enrolment_id == enrolment.id,
            Lesson.origin == "makeup",
            Lesson.teacher_id != new.teacher_id,
            Teacher.active.is_(False),
        )
    ).all()
    for lesson in rows:
        if _movable(lesson, effective, locked):
            lessons.cancel(session, lesson, "school")


def _drop_stale_clashes(session: Session, enrolment: Enrolment, effective: date) -> None:
    """Clashes of the old time that left no lesson behind."""
    for clash in session.scalars(
        select(LessonClash).where(
            LessonClash.enrolment_id == enrolment.id, LessonClash.date >= effective
        )
    ):
        owner = (
            Lesson.group_id == enrolment.group_id
            if enrolment.group_id
            else Lesson.enrolment_id == enrolment.id
        )
        left = session.scalar(
            select(Lesson.id)
            .where(owner, Lesson.origin == "regular", Lesson.date == clash.date)
            .limit(1)
        )
        if left is None:
            session.delete(clash)
    session.flush()


def _tell(
    session: Session,
    change: str,
    enrolments: Sequence[Enrolment],
    since: date,
    slot: Slot,
    new_ends: Sequence[Enrolment] = (),
) -> None:
    """`school.placement_changed`: one entry per child, in the family's language.
    `new_ends`: those whose end date this change moved; their entry says the new one."""
    refs = []
    for enrolment in enrolments:
        family = _family_of(session, enrolment)
        if family.erased_at is not None:
            continue
        course = session.get(Course, enrolment.course_id)
        refs.append(
            {
                "family_id": str(family.id),
                "student_name": session.get(Student, enrolment.student_id).name,
                "course_name": joining.course_name(course, course.instrument, family.language),
                **({"end_date": enrolment.end_date} if enrolment in new_ends else {}),
            }
        )
    if not refs:
        return
    place = joining.place_row(session, slot.teacher_id, slot.room_id)
    outbox.publish(
        session,
        "school.placement_changed",
        {
            "change": change,
            "families": refs,
            "from": since,
            "teacher_name": place["teacher_name"],
            "weekday": slot.weekday,
            "time": slot.start.strftime("%H:%M"),
            "room": place["room"],
            "building": place["building"],
        },
    )


def _keep_last_week(
    session: Session, enrolment: Enrolment, new: Slot, effective: date
) -> bool:
    """The lesson of the week of the end date is had under the new weekly time if and only
    if it was under the old one: moves the end date where needed, and says whether it did.
    A cancelled lesson of that week stays where it is, and so does the end. To be called
    before the row changes."""
    end = enrolment.end_date
    if end is None:
        return False
    monday = week_of(end)
    standing = lessons.week_lessons(session, enrolment).get(monday)
    if standing is not None and standing.status == "cancelled":
        return False
    old_day = lesson_rules.lesson_day(monday, *timetable.history_of(session, enrolment))
    new_day = monday + timedelta(days=new.weekday)
    term = session.get(Term, enrolment.term_id)

    def taught(day: date) -> bool:
        return day in timetable.weekly_dates(session, term, day.weekday(), term.starts_on)

    if effective <= old_day < end <= new_day and taught(old_day) and taught(new_day):
        enrolment.end_date = new_day + timedelta(days=1)
    elif effective <= new_day < end <= old_day:
        enrolment.end_date = new_day
    else:
        return False
    return True


# --- one enrolment -----------------------------------------------------------------------


def first_day_without(session: Session, enrolment: Enrolment, since: date) -> date:
    """`since`, or the day after it when it is today and a lesson is already under way:
    that one was had."""
    if since != clock.today():
        return since
    todays = session.scalars(
        select(Lesson)
        .join(LessonStudent, LessonStudent.lesson_id == Lesson.id)
        .where(
            LessonStudent.enrolment_id == enrolment.id,
            Lesson.origin != "makeup",
            Lesson.date == since,
        )
    )
    if any(lessons.has_started(lesson) for lesson in todays):
        return since + timedelta(days=1)
    return since


def change_enrolment(session: Session, enrolment_id: uuid.UUID, change: Change) -> date:
    """Another teacher, room or weekly time for an individual enrolment, from a date.
    Returns the day from which it applies."""
    timetable.lock(session)
    enrolment = _enrolment(session, enrolment_id)
    if enrolment.group_id is not None:
        raise ApiError(409, "enrolment_in_group", "Change the group's time instead")
    term = session.get(Term, enrolment.term_id)
    _check_since(session, change.since, term)
    effective, in_force, new = _plan(
        session, term, enrolment, change, max(change.since, enrolment.start_date)
    )
    movable, staying = _split(session, Lesson.enrolment_id == enrolment.id, effective)
    new_end = _keep_last_week(session, enrolment, new, effective)
    end = enrolment.end_date
    dates = [
        day
        for day in _new_dates(
            session, term, new, max(effective, enrolment.start_date), staying
        )
        if end is None or day < end
    ]
    if not dates:
        raise ApiError(409, "no_lessons_left", "No lesson left to change")
    course = session.get(Course, enrolment.course_id)
    timetable.place(
        session,
        timetable.Needs(course.kind, course.instrument, course.size_limit),
        teacher_id=new.teacher_id,
        room_id=new.room_id,
        start=new.start,
        minutes=enrolment.minutes,
        dates=dates,
        course_id=course.id,
        student_ids=[enrolment.student_id],
        new_lesson=True,
        ignore_lessons=[lesson.id for lesson in movable],
        concerts=False,  # a weekly time; the evening's lesson is cancelled below
    )
    before = {c: reenrolment.problem(session, c) for c in _pending(session, [enrolment.id])}
    moved = _move_rows(session, movable, dates, new)
    _change_enrolment_row(enrolment, new)
    _record(session, effective, in_force, enrolment_id=enrolment.id)
    _check_pending_still_fit(session, before)
    _cancel_orphaned_bookings(session, enrolment, effective, new)
    for lesson in moved:
        lessons.cancel_for_concert(session, lesson)
    _drop_stale_clashes(session, enrolment, effective)
    lessons.sync(session, enrolment)
    _tell(session, "moved", [enrolment], effective, new, [enrolment] if new_end else [])
    return effective


def end_enrolment(session: Session, enrolment_id: uuid.UUID, since: date) -> date:
    """No lessons from `since` on. Money already invoiced stays (A6). Returns the first
    day without lessons."""
    timetable.lock(session)
    enrolment = _enrolment(session, enrolment_id)
    term = session.get(Term, enrolment.term_id)
    _check_since(session, since, term)
    if enrolment.end_date is not None and since >= enrolment.end_date:
        raise _date_invalid()
    since = first_day_without(session, enrolment, since)
    slot = timetable.slot_on(session, enrolment, since)
    enrolment.end_date = since
    for confirmation in _pending(session, [enrolment.id]):
        confirmation.status, confirmation.decided_at = "declined", clock.now()
    session.flush()
    lessons.sync(session, enrolment)
    _tell(session, "ended", [enrolment], since, slot)
    return since


# --- a class group -----------------------------------------------------------------------


def _check_no_offers(session: Session, group: ClassGroup) -> None:
    """Offers and trials name the group's time; they are settled first."""
    has_offers = ApiError(409, "group_has_offers", "The group has open offers or trials")
    if session.scalar(
        select(Offer.id).where(Offer.group_id == group.id, Offer.status == "open").limit(1)
    ):
        raise has_offers
    shapes = timetable.group_shapes(session)
    trials = session.execute(
        select(Trial, Application.course_id)
        .join(Application, Application.id == Trial.application_id)
        .where(Trial.cancelled.is_(False), Trial.date >= clock.today())
    ).all()
    for trial, course_id in trials:
        if lesson_rules.has_started(trial.date, trial.starts_at, clock.now()):
            continue
        joined = timetable.joined_group(
            shapes,
            course_id,
            trial.date,
            trial.starts_at,
            timetable.end_time(trial.starts_at, trial.minutes),
            trial.teacher_id,
            trial.room_id,
        )
        if joined == group.id:
            raise has_offers


def _move_next_copy(session: Session, group: ClassGroup, old: Slot, new: Slot) -> None:
    """The next term's slot made for re-enrolment, while nobody is in it, follows if the
    new time is free then."""
    term = session.get(Term, group.term_id)
    following = reenrolment.next_term(session, term)
    if following is None:
        return
    copies = session.scalars(
        select(ClassGroup).where(
            ClassGroup.term_id == following.id,
            ClassGroup.course_id == group.course_id,
            ClassGroup.teacher_id == old.teacher_id,
            ClassGroup.room_id == old.room_id,
            ClassGroup.weekday == old.weekday,
            ClassGroup.starts_at == old.start,
        )
    ).all()
    for copy in copies:
        used = any(
            session.scalar(select(model.id).where(model.group_id == copy.id).limit(1))
            for model in (Offer, Enrolment)
        )
        dates = timetable.weekly_dates(session, following, new.weekday, clock.today())
        if used or not dates:
            continue
        course = session.get(Course, copy.course_id)
        try:
            timetable.place(
                session,
                timetable.Needs(course.kind, course.instrument, course.size_limit),
                teacher_id=new.teacher_id,
                room_id=new.room_id,
                start=new.start,
                minutes=copy.minutes,
                dates=dates,
                course_id=course.id,
                group_id=copy.id,
                new_group=True,
                ignore_group=copy.id,
            )
        except ApiError:
            continue
        _set_slot(copy, new)
        session.flush()


def change_group(session: Session, group_id: uuid.UUID, change: Change) -> date:
    """Another teacher, room or weekly time for a class group and all its members."""
    timetable.lock(session)
    group = session.get(ClassGroup, group_id)
    if group is None:
        raise ApiError(404, "group_not_found", "No such group")
    term = session.get(Term, group.term_id)
    _check_since(session, change.since, term)
    _check_no_offers(session, group)
    effective, in_force, new = _plan(session, term, group, change, change.since)
    members = [
        enrolment
        for enrolment in session.scalars(
            select(Enrolment)
            .where(Enrolment.group_id == group.id, Enrolment.status == "active")
            .order_by(Enrolment.created_at, Enrolment.id)
        )
        if (enrolment.end_date is None or enrolment.end_date > effective)
        and _family_of(session, enrolment).status != "left"
        and not lessons.erased(session, enrolment.student_id)
    ]
    movable, staying = _split(session, Lesson.group_id == group.id, effective)
    dates = _new_dates(session, term, new, effective, staying)
    course = session.get(Course, group.course_id)
    timetable.place(
        session,
        timetable.Needs(course.kind, course.instrument, course.size_limit),
        teacher_id=new.teacher_id,
        room_id=new.room_id,
        start=new.start,
        minutes=group.minutes,
        dates=dates,
        course_id=course.id,
        student_ids=[enrolment.student_id for enrolment in members],
        group_id=group.id,
        new_lesson=True,
        ignore_lessons=[lesson.id for lesson in movable],
        ignore_group=group.id,
        concerts=False,
    )
    before = {
        c: reenrolment.problem(session, c)
        for c in _pending(session, [enrolment.id for enrolment in members])
    }
    old = timetable.slot_of(group)
    new_ends = [  # before the group's row changes
        enrolment
        for enrolment in members
        if _keep_last_week(session, enrolment, new, effective)
    ]
    moved = _move_rows(session, movable, dates, new)
    _record(session, effective, in_force, group_id=group.id)
    _set_slot(group, new)
    for enrolment in members:
        _change_enrolment_row(enrolment, new)
    session.flush()
    _move_next_copy(session, group, old, new)
    _check_pending_still_fit(session, before)
    for lesson in moved:
        lessons.cancel_for_concert(session, lesson)
    for enrolment in members:
        _drop_stale_clashes(session, enrolment, effective)
        lessons.sync(session, enrolment)
    _tell(session, "moved", members, effective, new, new_ends)
    return effective


# --- what screens show -------------------------------------------------------------------


def _slot_row(session: Session, slot: Slot) -> dict:
    return {
        "weekday": slot.weekday,
        "start": slot.start.strftime("%H:%M"),
        **joining.place_row(session, slot.teacher_id, slot.room_id),
    }


def current_places(session: Session, family: Family) -> list[dict]:
    """The family's enrolments of terms not yet over that run or were ended."""
    rows = session.execute(
        select(Enrolment, Student, Term)
        .join(Student, Student.id == Enrolment.student_id)
        .join(Term, Term.id == Enrolment.term_id)
        .where(Student.family_id == family.id)
        .order_by(Term.starts_on, Student.created_at, Student.name, Enrolment.created_at)
    ).all()
    today = clock.today()
    result = []
    for enrolment, student, term in rows:
        over = enrolment.status != "active" and enrolment.end_date is None
        if term.ends_on < today or over:
            continue
        past, current = timetable.history_of(session, enrolment)
        ahead = [until for until, _ in past if until > today]
        result.append(
            {
                **joining.weekly_row(session, enrolment),
                "student_id": str(student.id),
                "student_name": student.name,
                "term": {"number": term.number, "start": term.starts_on, "end": term.ends_on},
                # While a change is still ahead: from when, and the time until then.
                "from": max(ahead) if ahead else None,
                "previous": _slot_row(session, lesson_rules.slot_on(today, past, current))
                if ahead
                else None,
                "end_date": enrolment.end_date,
            }
        )
    return result


def _inactive_teachers(session: Session) -> list[dict]:
    """Lessons and trials ahead of teachers whose account is switched off."""
    today = clock.today()
    now = clock.now()
    found = []

    def item(kind, row, course_name, students):
        return {
            "kind": kind,
            "id": str(row.id),
            "date": row.date,
            "start": row.starts_at.strftime("%H:%M"),
            "teacher_id": str(row.teacher_id),
            "teacher_name": session.get(Teacher, row.teacher_id).name,
            "room": session.get(Room, row.room_id).name,
            "course_name": course_name,
            "students": students,
        }

    query = (
        select(Lesson)
        .join(Teacher, Teacher.id == Lesson.teacher_id)
        .where(Teacher.active.is_(False), Lesson.status == "scheduled", Lesson.date >= today)
    )
    for lesson in session.scalars(query):
        if lesson_rules.has_started(lesson.date, lesson.starts_at, now):
            continue
        names = [
            session.get(Student, entry.student_id).name
            for entry in lessons.students_of(session, lesson.id)
        ]
        course = session.get(Course, lesson.course_id)
        found.append(item("lesson", lesson, course.name_cs, names))
    query = (
        select(Trial, Application)
        .join(Application, Application.id == Trial.application_id)
        .join(Teacher, Teacher.id == Trial.teacher_id)
        .where(Teacher.active.is_(False), Trial.cancelled.is_(False), Trial.date >= today)
    )
    for trial, application in session.execute(query).all():
        if lesson_rules.has_started(trial.date, trial.starts_at, now):
            continue
        course = session.get(Course, application.course_id) if application.course_id else None
        found.append(
            item(
                "trial",
                trial,
                joining.course_name(course, application.instrument, "cs"),
                [session.get(Student, application.student_id).name],
            )
        )
    return sorted(found, key=lambda one: (one["date"], one["start"], one["id"]))


def _clashes(session: Session) -> list[dict]:
    """Dates that clashed and still show it. A group lesson cancelled for its teacher or
    room is on the list of lessons to move instead."""
    rows = session.execute(
        select(LessonClash, Enrolment)
        .join(Enrolment, Enrolment.id == LessonClash.enrolment_id)
        .where(LessonClash.date >= clock.today(), Enrolment.status == "active")
        .order_by(LessonClash.date, LessonClash.id)
    ).all()
    found = []
    for clash, enrolment in rows:
        if enrolment.group_id and clash.code != "student_busy":
            continue
        if lessons.erased(session, enrolment.student_id):
            continue
        owner = (
            Lesson.group_id == enrolment.group_id
            if enrolment.group_id
            else Lesson.enrolment_id == enrolment.id
        )
        lesson = session.scalar(
            select(Lesson)
            .where(owner, Lesson.origin == "regular", Lesson.date == clash.date)
            .limit(1)
        )
        if enrolment.group_id:
            if lesson and session.get(LessonStudent, (lesson.id, enrolment.student_id)):
                continue
        elif lesson and lesson.status == "scheduled":
            continue
        slot = timetable.slot_on(session, enrolment, clash.date)
        course = session.get(Course, enrolment.course_id)
        found.append(
            {
                "id": str(clash.id),
                "date": clash.date,
                "start": (lesson.starts_at if lesson else slot.start).strftime("%H:%M"),
                "code": clash.code,
                "student_name": session.get(Student, enrolment.student_id).name,
                "family_id": str(_family_of(session, enrolment).id),
                "course_name": course.name_cs,
                "teacher_name": session.get(
                    Teacher, lesson.teacher_id if lesson else slot.teacher_id
                ).name,
            }
        )
    return found


def attention(session: Session) -> dict:
    return {"inactive_teacher": _inactive_teachers(session), "clashes": _clashes(session)}
