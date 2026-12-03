"""Lesson rows: made from enrolments, cancelled, marked and closed by month.

Every change here runs under `timetable.lock`, and no lesson dated in a closed month is
ever written (INV-3, A10): a request is refused, `sync` leaves such a date alone.
"""

import logging
import uuid
from collections.abc import Collection, Sequence
from datetime import date

from pydantic_core import to_jsonable_python
from sqlalchemy import select
from sqlalchemy.orm import Session

from songthrush_common import clock, outbox
from songthrush_common.errors import ApiError

from . import joining, lesson_rules, timetable
from .models import (
    Building,
    Concert,
    ConcertCancellation,
    ConcertItem,
    Confirmation,
    Course,
    Enrolment,
    Family,
    Lesson,
    LessonStudent,
    MakeupTime,
    MonthLock,
    Price,
    Refund,
    Room,
    SchoolYear,
    Student,
    Teacher,
    Term,
)

log = logging.getLogger("songthrush.lessons")


# --- closed months -----------------------------------------------------------------------


def locked_months(session: Session) -> set[str]:
    return set(session.scalars(select(MonthLock.month)))


def month_closed() -> ApiError:
    return ApiError(409, "month_closed", "The month is closed")


def check_open(session: Session, *days: date) -> None:
    """Under the timetable lock: refuse if one of the days is in a closed month."""
    if {lesson_rules.month_of(day) for day in days} & locked_months(session):
        raise month_closed()


# --- reading -----------------------------------------------------------------------------


def has_started(lesson: Lesson) -> bool:
    return lesson_rules.has_started(lesson.date, lesson.starts_at, clock.now())


def starts_iso(lesson: Lesson) -> str:
    return joining.starts_at(lesson.date, lesson.starts_at).isoformat()


def found(session: Session, lesson_id: uuid.UUID, teacher_id: uuid.UUID | None = None) -> Lesson:
    """The lesson; with `teacher_id`, only if it is that teacher's (else 404)."""
    lesson = session.get(Lesson, lesson_id)
    if lesson is None or (teacher_id is not None and lesson.teacher_id != teacher_id):
        raise ApiError(404, "lesson_not_found", "No such lesson")
    return lesson


def students_of(session: Session, lesson_id: uuid.UUID) -> list[LessonStudent]:
    return list(
        session.scalars(
            select(LessonStudent)
            .join(Student, Student.id == LessonStudent.student_id)
            .where(LessonStudent.lesson_id == lesson_id)
            .order_by(Student.name, Student.id)
        )
    )


def row(session: Session, lesson: Lesson) -> dict:
    """What every timetable shows of a lesson; students are added by whoever may see them."""
    room = session.get(Room, lesson.room_id)
    return {
        "id": str(lesson.id),
        "date": lesson.date,
        "start": lesson.starts_at.strftime("%H:%M"),
        "minutes": lesson.minutes,
        "kind": lesson.kind,
        "origin": lesson.origin,
        "status": lesson.status,
        "cancelled_by": lesson.cancelled_by,
        "course": joining.course_brief(session.get(Course, lesson.course_id)),
        "teacher_id": str(lesson.teacher_id),
        "teacher_name": session.get(Teacher, lesson.teacher_id).name,
        "room_id": str(room.id),
        "room": room.name,
        "building_id": str(room.building_id),
        "building": session.get(Building, room.building_id).name,
        "started": has_started(lesson),
    }


def erased(session: Session, student_id: uuid.UUID) -> bool:
    """Whether the student's family has been erased: nothing is written about it again."""
    student = session.get(Student, student_id)
    return session.get(Family, student.family_id).erased_at is not None


def family_refs(session: Session, lesson: Lesson) -> list[dict]:
    """The families of a lesson for an event, the course named in each one's language."""
    course = session.get(Course, lesson.course_id)
    refs = []
    for entry in students_of(session, lesson.id):
        student = session.get(Student, entry.student_id)
        family = session.get(Family, student.family_id)
        if family.erased_at is not None:
            continue
        refs.append(
            {
                "family_id": str(family.id),
                "student_name": student.name,
                "course_name": joining.course_name(course, course.instrument, family.language),
            }
        )
    return refs


# --- make-up sources ---------------------------------------------------------------------


def booking_of(session: Session, lesson_id: uuid.UUID) -> Lesson | None:
    """The scheduled make-up of a missed lesson, taken or still to come."""
    return session.scalar(
        select(Lesson).where(
            Lesson.source_lesson_id == lesson_id,
            Lesson.origin == "makeup",
            Lesson.status == "scheduled",
        )
    )


def sources(
    session: Session, student_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, tuple[lesson_rules.Source, Lesson]]:
    """Every individual regular lesson of these students as a make-up source, by id."""
    rows = session.execute(
        select(Lesson, LessonStudent)
        .join(LessonStudent, LessonStudent.lesson_id == Lesson.id)
        .where(
            LessonStudent.student_id.in_(student_ids),
            Lesson.kind == "individual",
            Lesson.origin == "regular",
        )
    ).all()
    booked = set(
        session.scalars(
            select(Lesson.source_lesson_id).where(
                Lesson.origin == "makeup",
                Lesson.status == "scheduled",
                Lesson.source_lesson_id.in_([lesson.id for lesson, _ in rows]),
            )
        )
    )
    result = {}
    for lesson, entry in rows:
        reason = lesson_rules.source_reason(
            kind=lesson.kind,
            origin=lesson.origin,
            status=lesson.status,
            cancelled_by=lesson.cancelled_by,
            mark=entry.mark,
        )
        source = lesson_rules.Source(
            lesson.id,
            entry.student_id,
            lesson.course_id,
            lesson.term_id,
            lesson.date,
            reason,
            lesson.id in booked,
        )
        result[lesson.id] = (source, lesson)
    return result


def _drop_unqualified_booking(session: Session, lesson: Lesson) -> None:
    """After a re-mark: a make-up still to come that `lesson` no longer gives is cancelled."""
    booking = booking_of(session, lesson.id)
    if booking is None or has_started(booking):
        return
    entry = students_of(session, lesson.id)[0]
    everything = sources(session, [entry.student_id])
    if lesson.id not in everything:
        return
    if not lesson_rules.qualifies(everything[lesson.id][0], [s for s, _ in everything.values()]):
        cancel(session, booking, "school")


# --- cancelling --------------------------------------------------------------------------


def cancel(session: Session, lesson: Lesson, by: str, note: str | None = None) -> None:
    """Cancel one scheduled lesson, by "teacher", "school" or "parent".

    The one way a lesson is cancelled (concerts use it too). A make-up time is free
    again when the parent cancels and withdrawn otherwise; the teacher's and the school's
    cancellations publish `school.lesson_cancelled`.
    """
    timetable.lock(session)
    check_open(session, lesson.date)
    if lesson.status == "cancelled":
        raise ApiError(409, "lesson_cancelled", "The lesson is cancelled")
    lesson.status = "cancelled"
    lesson.cancelled_by = by
    lesson.cancelled_at = clock.now()
    if note is not None:
        for entry in students_of(session, lesson.id):
            if not erased(session, entry.student_id):
                entry.note = note
    if lesson.makeup_time_id is not None:
        offered = session.get(MakeupTime, lesson.makeup_time_id)
        offered.status = "open" if by == "parent" else "withdrawn"
    session.flush()
    if by == "parent":
        return
    _tell_cancelled(session, lesson, family_refs(session, lesson))


def _tell_cancelled(session: Session, lesson: Lesson, families: list[dict]) -> None:
    outbox.publish(
        session,
        "school.lesson_cancelled",
        {
            "lesson_id": lesson.id,
            "families": families,
            "starts_at": starts_iso(lesson),
            "teacher_name": session.get(Teacher, lesson.teacher_id).name,
            "same_day": lesson.date == clock.today(),
        },
    )


def _restore(session: Session, lesson: Lesson) -> None:
    """A cancelled lesson that did take place after all, if its time is still free."""

    def taken() -> ApiError:
        return ApiError(409, "makeup_booked", "It was made up, moved or paid back already")

    moved = session.scalar(
        select(Lesson.id)
        .where(Lesson.source_lesson_id == lesson.id, Lesson.origin == "moved")
        .limit(1)
    )
    # A make-up is also not restored once the lesson it makes up was paid back.
    paid = [lesson.id]
    if lesson.origin == "makeup" and lesson.source_lesson_id is not None:
        paid.append(lesson.source_lesson_id)
    refunded = session.scalar(select(Refund.id).where(Refund.lesson_id.in_(paid)).limit(1))
    if booking_of(session, lesson.id) or moved or refunded:
        raise taken()
    entries = students_of(session, lesson.id)
    if lesson.origin == "makeup":
        if lesson.cancelled_by == "parent":
            raise ApiError(409, "booking_cancelled", "The parent cancelled this booking")
        # The entitlement came back with the cancellation: it must not be used elsewhere.
        everything = sources(session, [entries[0].student_id])
        source = everything.get(lesson.source_lesson_id)
        if source is None or not lesson_rules.can_book(
            source[0], [s for s, _ in everything.values()]
        ):
            raise taken()
    problems = timetable.clashing_dates(
        session,
        teacher_id=lesson.teacher_id,
        room_id=lesson.room_id,
        start=lesson.starts_at,
        minutes=lesson.minutes,
        dates=[lesson.date],
        student_ids=[entry.student_id for entry in entries],
        group_id=lesson.group_id,
        concerts=True,
    )
    if problems:
        raise ApiError(409, problems[lesson.date], "The time has been taken since")
    lesson.status = "scheduled"
    lesson.cancelled_by = None
    lesson.cancelled_at = None
    # Staff marks from before the cancellation are given anew; a parent's excuse stays.
    for entry in entries:
        if entry.marked_by == "staff":
            entry.mark = entry.marked_by = None
    if lesson.makeup_time_id is not None:
        session.get(MakeupTime, lesson.makeup_time_id).status = "booked"
    session.flush()


# --- marking -----------------------------------------------------------------------------


def mark(
    session: Session, lesson: Lesson, entries: Sequence[tuple[uuid.UUID, str, str | None]]
) -> None:
    """Staff mark students (student, mark, note or None to keep) of a started lesson."""
    timetable.lock(session)
    check_open(session, lesson.date)
    if not has_started(lesson):
        raise ApiError(409, "lesson_not_started", "The lesson has not started")
    students = {entry.student_id: entry for entry in students_of(session, lesson.id)}
    if any(student_id not in students for student_id, _, _ in entries):
        raise ApiError(404, "student_not_found", "Not a student of this lesson")
    if lesson.status == "cancelled":
        _restore(session, lesson)
    for student_id, value, note in entries:
        entry = students[student_id]
        entry.mark, entry.marked_by, entry.excused_at = value, "staff", None
        if note is not None and not erased(session, student_id):
            entry.note = note
    session.flush()
    _drop_unqualified_booking(session, lesson)


# --- concerts ----------------------------------------------------------------------------


def clashes_with(session: Session, lesson: Lesson, concert: Concert) -> bool:
    """Whether the lesson cannot take place beside the concert: the hall at the same time,
    or a teacher of the program (with the time to change buildings)."""
    taken = timetable.Booking(
        concert.date,
        concert.starts_at,
        timetable.end_time(concert.starts_at, concert.minutes),
        None,
        concert.room_id,
        session.get(Room, concert.room_id).building_id,
    )
    mine = timetable.Booking(
        lesson.date,
        lesson.starts_at,
        timetable.end_time(lesson.starts_at, lesson.minutes),
        lesson.teacher_id,
        lesson.room_id,
        session.get(Room, lesson.room_id).building_id,
    )
    if mine.day != taken.day:
        return False
    if mine.room_id == taken.room_id and timetable.overlaps(mine, taken):
        return True
    performs = session.scalar(
        select(ConcertItem.position)
        .where(ConcertItem.concert_id == concert.id, ConcertItem.teacher_id == lesson.teacher_id)
        .limit(1)
    )
    return performs is not None and timetable.too_close(mine, taken)


def _cancel_for_concert(session: Session, lesson: Lesson) -> None:
    """A lesson made on the evening of a planned concert is cancelled at once."""
    concerts = session.scalars(
        select(Concert)
        .where(Concert.status == "planned", Concert.date == lesson.date)
        .order_by(Concert.starts_at, Concert.id)
    )
    for concert in concerts:
        if clashes_with(session, lesson, concert):
            cancel(session, lesson, "school")
            session.add(ConcertCancellation(concert_id=concert.id, lesson_id=lesson.id))
            session.flush()
            return


# --- lessons of an enrolment -------------------------------------------------------------


def _untouched(entry: LessonStudent) -> bool:
    return entry.mark is None and not entry.note


def _remove_student(session: Session, lesson: Lesson, entry: LessonStudent) -> None:
    """A lesson left without students goes too."""
    session.delete(entry)
    session.flush()
    if not students_of(session, lesson.id):
        session.delete(lesson)
        session.flush()


def _upcoming(session: Session, enrolment: Enrolment, locked: set[str]):
    """This enrolment's scheduled lessons not yet started, outside closed months."""
    rows = session.execute(
        select(Lesson, LessonStudent)
        .join(LessonStudent, LessonStudent.lesson_id == Lesson.id)
        .where(
            LessonStudent.enrolment_id == enrolment.id,
            Lesson.status == "scheduled",
            Lesson.date >= clock.today(),
        )
        .order_by(Lesson.date)
    ).all()
    return [
        (lesson, entry)
        for lesson, entry in rows
        if not has_started(lesson) and lesson_rules.month_of(lesson.date) not in locked
    ]


def _remove_free_days(
    session: Session, enrolment: Enrolment, teaching: set[date], locked: set[str]
) -> None:
    """A15: untouched future regular lessons on dates that are no longer teaching dates."""
    for lesson, entry in _upcoming(session, enrolment, locked):
        if lesson.origin != "regular" or lesson.date in teaching:
            continue
        # A group lesson is changed only if nobody in it has been marked or noted.
        if all(_untouched(other) for other in students_of(session, lesson.id)):
            _remove_student(session, lesson, entry)


def _log_skip(enrolment: Enrolment, day: date, problem: str) -> None:
    log.warning("lesson of enrolment %s on %s skipped: %s", enrolment.id, day, problem)


def _join(session: Session, enrolment: Enrolment, lessons: Sequence[Lesson]) -> None:
    """Add a group member to lessons of the group that exist."""
    for lesson in lessons:
        if session.get(LessonStudent, (lesson.id, enrolment.student_id)) is not None:
            continue
        if lesson.status == "scheduled":
            problems = timetable.clashing_dates(
                session,
                teacher_id=lesson.teacher_id,
                room_id=lesson.room_id,
                start=lesson.starts_at,
                minutes=lesson.minutes,
                dates=[lesson.date],
                student_ids=[enrolment.student_id],
                group_id=lesson.group_id,
                new_lesson=False,
            )
            if problems:
                _log_skip(enrolment, lesson.date, problems[lesson.date])
                continue
        session.add(
            LessonStudent(
                lesson_id=lesson.id, student_id=enrolment.student_id, enrolment_id=enrolment.id
            )
        )
        session.flush()
        _tell_joiner(session, lesson, enrolment.student_id)


def _tell_joiner(session: Session, lesson: Lesson, student_id: uuid.UUID) -> None:
    """A member who joins a lesson already cancelled for a concert is told, alone."""
    if lesson.status != "cancelled" or not session.scalar(
        select(ConcertCancellation.lesson_id)
        .where(ConcertCancellation.lesson_id == lesson.id)
        .limit(1)
    ):
        return
    family_id = str(session.get(Student, student_id).family_id)
    refs = [ref for ref in family_refs(session, lesson) if ref["family_id"] == family_id]
    _tell_cancelled(session, lesson, refs)


def _add_missing(
    session: Session, enrolment: Enrolment, dates: Sequence[date], locked: set[str]
) -> None:
    """The first time every date; later only lessons not yet started."""
    now = clock.now()

    def wanted(day: date, start) -> bool:
        if lesson_rules.month_of(day) in locked:
            return False
        return not enrolment.lessons_generated or not lesson_rules.has_started(day, start, now)

    group = enrolment.group_id
    owner = Lesson.group_id == group if group else Lesson.enrolment_id == enrolment.id
    existing = {
        lesson.date: lesson
        for lesson in session.scalars(select(Lesson).where(owner, Lesson.origin == "regular"))
    }
    wanted_dates = [day for day in dates if wanted(day, enrolment.starts_at)]
    missing = [day for day in wanted_dates if day not in existing]
    problems = timetable.clashing_dates(
        session,
        teacher_id=enrolment.teacher_id,
        room_id=enrolment.room_id,
        start=enrolment.starts_at,
        minutes=enrolment.minutes,
        dates=missing,
        student_ids=[enrolment.student_id],
        group_id=group,
    )
    for day in missing:
        if day in problems:
            _log_skip(enrolment, day, problems[day])
            continue
        lesson = Lesson(
            id=uuid.uuid4(),
            kind="group" if group else "individual",
            origin="regular",
            course_id=enrolment.course_id,
            term_id=enrolment.term_id,
            group_id=group,
            enrolment_id=None if group else enrolment.id,
            teacher_id=enrolment.teacher_id,
            room_id=enrolment.room_id,
            date=day,
            starts_at=enrolment.starts_at,
            minutes=enrolment.minutes,
            status="scheduled",
        )
        session.add(lesson)
        session.flush()
        session.add(
            LessonStudent(
                lesson_id=lesson.id, student_id=enrolment.student_id, enrolment_id=enrolment.id
            )
        )
        session.flush()
        _cancel_for_concert(session, lesson)
    if group:
        joined = [existing[day] for day in wanted_dates if day in existing]
        # Lessons of the group that were moved, from the member's start date.
        joined += [
            lesson
            for lesson in session.scalars(
                select(Lesson).where(
                    Lesson.group_id == group,
                    Lesson.origin == "moved",
                    Lesson.date >= enrolment.start_date,
                )
            )
            if wanted(lesson.date, lesson.starts_at)
        ]
        _join(session, enrolment, joined)


def _withdraw(session: Session, enrolment: Enrolment, locked: set[str]) -> None:
    """For an ended enrolment: what lies ahead goes, a parent's excuses included;
    cancelled and staff-marked lessons stay.

    A make-up booking is cancelled as the parent would, and a pending re-enrolment is
    declined.
    """
    for lesson, entry in _upcoming(session, enrolment, locked):
        if lesson.origin == "makeup":
            cancel(session, lesson, "parent")
        elif entry.mark is None or entry.marked_by == "parent":
            _remove_student(session, lesson, entry)
    for confirmation in session.scalars(
        select(Confirmation).where(
            Confirmation.enrolment_id == enrolment.id, Confirmation.status == "pending"
        )
    ):
        confirmation.status, confirmation.decided_at = "declined", clock.now()
    session.flush()


def _publish_if_changed(
    session: Session, enrolment: Enrolment, term: Term, total: int, billable: int
) -> None:
    """`school.enrolment_changed` with the whole state, only when it differs from the last."""
    student = session.get(Student, enrolment.student_id)
    family = session.get(Family, student.family_id)
    course = session.get(Course, enrolment.course_id)
    year = session.get(SchoolYear, term.year_id)
    price = session.get(Price, (term.year_id, course.id))
    half = "term" if family.language == "en" else "pololetí"
    term_name = (
        f"{year.name}, {half} {term.number}"
        if family.language == "en"
        else f"{year.name}, {term.number}. {half}"
    )
    state = to_jsonable_python(
        {
            "enrolment_id": enrolment.id,
            "family_id": family.id,
            "student_id": student.id,
            "student_name": student.name,
            "term_id": term.id,
            "term_name": term_name,
            "year_name": year.name,
            "term_number": term.number,
            "term_start": term.starts_on,
            "term_end": term.ends_on,
            "course_id": course.id,
            "course_name": joining.course_name(course, course.instrument, family.language),
            "course_name_cs": course.name_cs,
            "course_name_en": course.name_en,
            "kind": course.kind,
            "teacher_id": enrolment.teacher_id,
            "term_price": price.amount if price else None,
            "lessons_total": total,
            "lessons_billable": billable,
            "status": enrolment.status,
        }
    )
    if enrolment.published == state:
        return
    enrolment.published = state
    enrolment.event_version = (enrolment.event_version or 0) + 1
    session.flush()
    outbox.publish(
        session, "school.enrolment_changed", {**state, "version": enrolment.event_version}
    )


def sync(session: Session, enrolment: Enrolment) -> None:
    """Make the lessons and the event of one enrolment match it. Safe to repeat.
    An erased family's enrolment is left as it is."""
    timetable.lock(session)
    session.flush()
    if erased(session, enrolment.student_id):
        return
    term = session.get(Term, enrolment.term_id)
    locked = locked_months(session)
    whole = timetable.weekly_dates(session, term, enrolment.weekday, term.starts_on)
    billable = [day for day in whole if day >= enrolment.start_date]
    if enrolment.status == "active":
        _remove_free_days(session, enrolment, set(whole), locked)
        _add_missing(session, enrolment, billable, locked)
        enrolment.lessons_generated = True
        session.flush()
    else:
        _withdraw(session, enrolment, locked)
    _publish_if_changed(session, enrolment, term, len(whole), len(billable))


def _sync_where(session: Session, query) -> None:
    timetable.lock(session)
    session.flush()
    for enrolment in session.scalars(query.order_by(Enrolment.created_at, Enrolment.id)).all():
        sync(session, enrolment)


def sync_all(session: Session) -> None:
    """The `sync-lessons` job: also makes the lessons of enrolments older than lessons."""
    _sync_where(session, select(Enrolment))


def sync_year(session: Session, year_id: uuid.UUID) -> None:
    """After a change of a year's terms, breaks or prices."""
    terms = select(Term.id).where(Term.year_id == year_id)
    _sync_where(session, select(Enrolment).where(Enrolment.term_id.in_(terms)))


def sync_family(session: Session, family_id: uuid.UUID) -> None:
    """After a change of a family's or child's data that events carry."""
    students = select(Student.id).where(Student.family_id == family_id)
    _sync_where(session, select(Enrolment).where(Enrolment.student_id.in_(students)))


# --- closing a month ---------------------------------------------------------------------


def close_month(session: Session, month: str) -> dict:
    """Lock a month that has ended and is fully marked, and say what was taught in it."""
    bounds = lesson_rules.month_bounds(month)
    if bounds is None:
        raise ApiError(422, "invalid_request", "A month is YYYY-MM", fields=["path.month"])
    timetable.lock(session)
    first, last = bounds
    if last >= clock.today():
        raise ApiError(409, "month_not_ended", "The month has not ended")
    lessons = session.scalars(
        select(Lesson)
        .where(Lesson.date >= first, Lesson.date <= last)
        .order_by(Lesson.date, Lesson.starts_at, Lesson.id)
    ).all()
    if session.get(MonthLock, month) is None:
        unmarked = [
            lesson
            for lesson in lessons
            if lesson.status == "scheduled"
            and any(entry.mark is None for entry in students_of(session, lesson.id))
        ]
        if unmarked:
            raise ApiError(
                409,
                "month_unmarked",
                "Some lessons are not marked",
                lessons=[
                    {
                        "lesson_id": str(lesson.id),
                        "date": lesson.date.isoformat(),
                        "start": lesson.starts_at.strftime("%H:%M"),
                        "teacher_id": str(lesson.teacher_id),
                        "teacher_name": session.get(Teacher, lesson.teacher_id).name,
                    }
                    for lesson in unmarked
                ],
            )
        session.add(MonthLock(month=month))
        session.flush()
    return {
        "month": month,
        "lessons": [
            {
                "lesson_id": str(lesson.id),
                "date": lesson.date,
                "teacher_id": str(lesson.teacher_id),
                "teacher_name": session.get(Teacher, lesson.teacher_id).name,
                "kind": lesson.kind,
                "minutes": lesson.minutes,
                "status": "cancelled" if lesson.status == "cancelled" else "held",
            }
            for lesson in lessons
        ],
    }
