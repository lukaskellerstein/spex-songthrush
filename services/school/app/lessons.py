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
    LessonClash,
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
    """The scheduled make-up of a missed lesson, taken or still to come. A released one
    (excused, of a cancelled lesson) is not one."""
    return session.scalar(
        select(Lesson).where(
            Lesson.source_lesson_id == lesson_id,
            Lesson.origin == "makeup",
            Lesson.status == "scheduled",
            Lesson.released.is_(False),
        )
    )


def sources(
    session: Session, student_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, tuple[lesson_rules.Source, Lesson]]:
    """Every individual regular lesson of these students as a make-up source, by id.

    A lesson from the day its enrolment ended on gives nothing (unless it was made up
    already).
    """
    rows = session.execute(
        select(Lesson, LessonStudent, Enrolment.end_date)
        .join(LessonStudent, LessonStudent.lesson_id == Lesson.id)
        .join(Enrolment, Enrolment.id == LessonStudent.enrolment_id)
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
                Lesson.released.is_(False),
                Lesson.source_lesson_id.in_([lesson.id for lesson, _, _ in rows]),
            )
        )
    )
    result = {}
    for lesson, entry, end_date in rows:
        if end_date is not None and lesson.date >= end_date and lesson.id not in booked:
            continue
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
    lesson.released = False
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
            # A text message about a lesson already over would help nobody.
            "same_day": lesson.date == clock.today() and not has_started(lesson),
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


def _settle_release(session: Session, makeup: Lesson) -> None:
    """After marking a make-up: excused, of a lesson the teacher or school cancelled, it
    gives the entitlement back; marked as used again, it takes it, and a second booking
    still ahead is cancelled."""
    source = (
        session.get(Lesson, makeup.source_lesson_id) if makeup.source_lesson_id else None
    )
    entries = students_of(session, makeup.id)
    released = source is not None and lesson_rules.releases(
        origin=makeup.origin,
        mark=entries[0].mark,
        source_status=source.status,
        source_cancelled_by=source.cancelled_by,
    )
    if makeup.released and not released and source is not None:
        other = booking_of(session, source.id)
        refunded = session.scalar(select(Refund.id).where(Refund.lesson_id == source.id))
        if refunded or (other is not None and has_started(other)):
            raise ApiError(409, "makeup_booked", "It was made up or paid back already")
        if other is not None:
            cancel(session, other, "school")
    makeup.released = released
    session.flush()


def mark(
    session: Session,
    lesson: Lesson,
    entries: Sequence[tuple[uuid.UUID, str, str | None]],
    *,
    office: bool,
) -> None:
    """Staff mark students (student, mark, note or None to keep) of a started lesson.

    Marking a cancelled lesson restores it; one the school cancelled only by the office,
    and the families are told.
    """
    timetable.lock(session)
    check_open(session, lesson.date)
    if not has_started(lesson):
        raise ApiError(409, "lesson_not_started", "The lesson has not started")
    students = {entry.student_id: entry for entry in students_of(session, lesson.id)}
    if any(student_id not in students for student_id, _, _ in entries):
        raise ApiError(404, "student_not_found", "Not a student of this lesson")
    school_restored = lesson.status == "cancelled" and lesson.cancelled_by == "school"
    if school_restored and not office:
        raise ApiError(409, "restore_office_only", "Only the office restores this lesson")
    if lesson.status == "cancelled":
        _restore(session, lesson)
    for student_id, value, note in entries:
        entry = students[student_id]
        entry.mark, entry.marked_by, entry.excused_at = value, "staff", None
        if note is not None and not erased(session, student_id):
            entry.note = note
    session.flush()
    if lesson.origin == "makeup":
        _settle_release(session, lesson)
    _drop_unqualified_booking(session, lesson)
    if school_restored:
        outbox.publish(
            session,
            "school.lesson_restored",
            {
                "lesson_id": lesson.id,
                "families": family_refs(session, lesson),
                "starts_at": starts_iso(lesson),
                "teacher_name": session.get(Teacher, lesson.teacher_id).name,
            },
        )


def excuse(session: Session, lesson: Lesson, entry: LessonStudent) -> None:
    """The parent's excuse, also when the office takes it down: 24 hours or more before
    the start it counts as excused, later as not (A11). Under the timetable lock."""
    check_open(session, lesson.date)
    if lesson.status == "cancelled":
        raise ApiError(409, "lesson_cancelled", "The lesson is cancelled")
    if has_started(lesson):
        raise ApiError(409, "lesson_started", "The lesson has started")
    if entry.mark is not None:
        raise ApiError(409, "already_excused", "Excused already")
    now = clock.now()
    if lesson.origin == "makeup" and lesson_rules.in_time(lesson.date, lesson.starts_at, now):
        raise ApiError(409, "lesson_is_makeup", "Cancel the booking instead")
    entry.mark = lesson_rules.excuse_mark(lesson.date, lesson.starts_at, now)
    entry.marked_by, entry.excused_at = "parent", now


# --- concerts ----------------------------------------------------------------------------


def clashes_with(session: Session, lesson: Lesson, concert: Concert) -> bool:
    """Whether the lesson cannot take place beside the concert: the hall at the same time,
    or a teacher or performer of the program (with the time to change buildings)."""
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
    attending = select(LessonStudent.student_id).where(LessonStudent.lesson_id == lesson.id)
    performs = session.scalar(
        select(ConcertItem.position)
        .where(
            ConcertItem.concert_id == concert.id,
            (ConcertItem.teacher_id == lesson.teacher_id)
            | ConcertItem.student_id.in_(attending),
        )
        .limit(1)
    )
    return performs is not None and timetable.too_close(mine, taken)


def record_concert_cancellation(
    session: Session, concert_id: uuid.UUID, lesson_id: uuid.UUID
) -> None:
    if session.get(ConcertCancellation, (concert_id, lesson_id)) is None:
        session.add(ConcertCancellation(concert_id=concert_id, lesson_id=lesson_id))
        session.flush()


def cancel_for_concert(session: Session, lesson: Lesson) -> None:
    """A lesson made on the evening of a planned concert is cancelled at once."""
    concerts = session.scalars(
        select(Concert)
        .where(Concert.status == "planned", Concert.date == lesson.date)
        .order_by(Concert.starts_at, Concert.id)
    )
    for concert in concerts:
        if clashes_with(session, lesson, concert):
            cancel(session, lesson, "school")
            record_concert_cancellation(session, concert.id, lesson.id)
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


def _record_clash(session: Session, enrolment: Enrolment, day: date, code: str) -> None:
    """Once per enrolment and date, for the office's attention."""
    log.warning("lesson of enrolment %s on %s clashes: %s", enrolment.id, day, code)
    known = session.scalar(
        select(LessonClash.id).where(
            LessonClash.enrolment_id == enrolment.id, LessonClash.date == day
        )
    )
    if known is None:
        session.add(LessonClash(enrolment_id=enrolment.id, date=day, code=code))
        session.flush()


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
                _record_clash(session, enrolment, lesson.date, problems[lesson.date])
                continue
        session.add(
            LessonStudent(
                lesson_id=lesson.id, student_id=enrolment.student_id, enrolment_id=enrolment.id
            )
        )
        session.flush()
        _tell_joiner(session, lesson, enrolment.student_id)
        # A performer joining brings the concert with them: the lesson is cancelled whole.
        if lesson.status == "scheduled" and not has_started(lesson):
            cancel_for_concert(session, lesson)


def _tell_joiner(session: Session, lesson: Lesson, student_id: uuid.UUID) -> None:
    """A member who joins a lesson already cancelled for a concert, or made cancelled for
    a clash, is told, alone."""
    if lesson.status != "cancelled":
        return
    concert = session.scalar(
        select(ConcertCancellation.lesson_id)
        .where(ConcertCancellation.lesson_id == lesson.id)
        .limit(1)
    )
    clashed = not has_started(lesson) and session.scalar(
        select(LessonClash.id)
        .join(Enrolment, Enrolment.id == LessonClash.enrolment_id)
        .where(
            Enrolment.group_id == lesson.group_id,
            LessonClash.date == lesson.date,
            LessonClash.code.in_(("teacher_busy", "room_busy")),
        )
        .limit(1)
    )
    if not (concert or clashed):
        return
    family_id = str(session.get(Student, student_id).family_id)
    refs = [ref for ref in family_refs(session, lesson) if ref["family_id"] == family_id]
    _tell_cancelled(session, lesson, refs)


def _add_missing(
    session: Session,
    enrolment: Enrolment,
    slots: dict[date, lesson_rules.Slot],
    locked: set[str],
) -> None:
    """The first time every date; later only lessons not yet started. A week that has a
    regular lesson already, whatever became of it, gets no other.

    A date that clashes is not dropped: the lesson is made cancelled by the school, so the
    make-up and money-back rules apply. A group member who is busy elsewhere while the
    group's lesson can take place is only listed for the office.
    """
    now = clock.now()

    def wanted(day: date, start) -> bool:
        if lesson_rules.month_of(day) in locked:
            return False
        return not enrolment.lessons_generated or not lesson_rules.has_started(day, start, now)

    group = enrolment.group_id
    owner = Lesson.group_id == group if group else Lesson.enrolment_id == enrolment.id
    existing = list(
        session.scalars(
            select(Lesson).where(owner, Lesson.origin == "regular").order_by(Lesson.date)
        )
    )
    taken_weeks = {lesson_rules.week_of(lesson.date) for lesson in existing}
    wanted_dates = [day for day, slot in slots.items() if wanted(day, slot.start)]
    missing: dict[lesson_rules.Slot, list[date]] = {}
    for day in wanted_dates:
        if lesson_rules.week_of(day) not in taken_weeks:
            missing.setdefault(slots[day], []).append(day)
    problems: dict[date, str] = {}
    for slot, days in missing.items():
        problems |= timetable.clashing_dates(
            session,
            teacher_id=slot.teacher_id,
            room_id=slot.room_id,
            start=slot.start,
            minutes=enrolment.minutes,
            dates=days,
            student_ids=[enrolment.student_id],
            group_id=group,
        )
    for day in sorted(day for days in missing.values() for day in days):
        problem, slot = problems.get(day), slots[day]
        if problem:
            _record_clash(session, enrolment, day, problem)
            if group and problem == "student_busy":
                continue
        lesson = Lesson(
            id=uuid.uuid4(),
            kind="group" if group else "individual",
            origin="regular",
            course_id=enrolment.course_id,
            term_id=enrolment.term_id,
            group_id=group,
            enrolment_id=None if group else enrolment.id,
            teacher_id=slot.teacher_id,
            room_id=slot.room_id,
            date=day,
            starts_at=slot.start,
            minutes=enrolment.minutes,
            status="cancelled" if problem else "scheduled",
            cancelled_by="school" if problem else None,
            cancelled_at=clock.now() if problem else None,
        )
        session.add(lesson)
        session.flush()
        session.add(
            LessonStudent(
                lesson_id=lesson.id, student_id=enrolment.student_id, enrolment_id=enrolment.id
            )
        )
        session.flush()
        if not problem:
            cancel_for_concert(session, lesson)
        elif not has_started(lesson):
            _tell_cancelled(session, lesson, family_refs(session, lesson))
    if group:
        weeks = {lesson_rules.week_of(day) for day in wanted_dates}

        def mine(lesson: Lesson) -> bool:
            return (
                lesson.date >= enrolment.start_date
                and (enrolment.end_date is None or lesson.date < enrolment.end_date)
                and wanted(lesson.date, lesson.starts_at)
            )

        joined = [
            lesson
            for lesson in existing
            if lesson_rules.week_of(lesson.date) in weeks and mine(lesson)
        ]
        # Lessons of the group that were moved, from the member's start date.
        joined += [
            lesson
            for lesson in session.scalars(
                select(Lesson).where(Lesson.group_id == group, Lesson.origin == "moved")
            )
            if mine(lesson)
        ]
        _join(session, enrolment, joined)


def _remove_after_end(session: Session, enrolment: Enrolment, locked: set[str]) -> None:
    """For an enrolment with an end date: from that day on, the regular and moved lessons
    ahead that staff have not marked go, and so do the bookings that make them up.
    Earlier lessons, their entitlements and their bookings stay."""
    lost = session.scalars(
        select(Lesson)
        .join(LessonStudent, LessonStudent.lesson_id == Lesson.id)
        .where(
            LessonStudent.enrolment_id == enrolment.id,
            Lesson.origin != "makeup",
            Lesson.date >= enrolment.end_date,
        )
    ).all()
    for lesson in lost:
        booking = booking_of(session, lesson.id)
        if booking is None or has_started(booking):
            continue
        if lesson_rules.month_of(booking.date) not in locked:
            cancel(session, booking, "parent")
    for lesson, entry in _upcoming(session, enrolment, locked):
        if lesson.origin == "makeup" or lesson.date < enrolment.end_date:
            continue
        # One that was made up already keeps its history.
        if entry.marked_by != "staff" and booking_of(session, lesson.id) is None:
            _remove_student(session, lesson, entry)
    session.flush()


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
    session: Session,
    enrolment: Enrolment,
    term: Term,
    total: int,
    billable: int,
    teacher_id: uuid.UUID,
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
            "teacher_id": teacher_id,
            "term_price": price.amount if price else None,
            "lessons_total": total,
            "lessons_billable": billable,
            "status": enrolment.status,
            # Only for individual lessons: what the school writes to by instrument.
            **({"instrument": course.instrument} if course.kind == "individual" else {}),
            # Only when set: the first day without lessons.
            **({"end_date": enrolment.end_date} if enrolment.end_date else {}),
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


def week_lessons(session: Session, enrolment: Enrolment) -> dict[date, Lesson]:
    """The regular lesson of each week (by Monday) that has one. It may stand off the
    weekly time of its week: a change leaves a cancelled lesson where it is."""
    group = enrolment.group_id
    owner = Lesson.group_id == group if group else Lesson.enrolment_id == enrolment.id
    rows = session.scalars(select(Lesson).where(owner, Lesson.origin == "regular"))
    return {lesson_rules.week_of(lesson.date): lesson for lesson in rows}


def sync(session: Session, enrolment: Enrolment) -> None:
    """Make the lessons and the event of one enrolment match it. Safe to repeat.
    An erased family's enrolment is left as it is.

    Lessons follow the weekly time of their date; the counts in the event are of the
    weekday the enrolment is billed on, so a change of time changes no money. With an
    end date, such a date counts if the lesson of its week is before the end: the one
    there is, where it stands, else by the weekly time.
    """
    timetable.lock(session)
    session.flush()
    if erased(session, enrolment.student_id):
        return
    student = session.get(Student, enrolment.student_id)
    leaving = session.get(Family, student.family_id).status == "left"
    today = clock.today()
    if enrolment.status == "active" and enrolment.end_date and enrolment.end_date <= today:
        enrolment.status = "ended"
    term = session.get(Term, enrolment.term_id)
    locked = locked_months(session)
    past, current = timetable.history_of(session, enrolment)
    slots = lesson_rules.slot_dates(
        term.starts_on,
        term.ends_on,
        timetable.breaks_of(session, term.year_id),
        past,
        current,
    )
    weekday = enrolment.billing_weekday
    whole = timetable.weekly_dates(
        session, term, enrolment.weekday if weekday is None else weekday, term.starts_on
    )

    def attends(day: date) -> bool:
        end = enrolment.end_date
        return day >= enrolment.start_date and (end is None or day < end)

    had = {week: lesson.date for week, lesson in week_lessons(session, enrolment).items()}

    def billed(day: date) -> bool:
        end = enrolment.end_date
        week = lesson_rules.week_of(day)
        return day >= enrolment.start_date and (
            end is None
            or (had.get(week) or lesson_rules.lesson_day(week, past, current)) < end
        )

    billable = [day for day in whole if billed(day)]
    if enrolment.status == "active":
        if enrolment.end_date:
            _remove_after_end(session, enrolment, locked)
        _remove_free_days(session, enrolment, set(slots), locked)
        mine = {day: slot for day, slot in slots.items() if attends(day)}
        _add_missing(session, enrolment, mine, locked)
        enrolment.lessons_generated = True
        session.flush()
    elif enrolment.end_date and not leaving:
        _remove_after_end(session, enrolment, locked)
    else:
        _withdraw(session, enrolment, locked)
    teacher_id = lesson_rules.slot_on(today, past, current).teacher_id
    _publish_if_changed(session, enrolment, term, len(whole), len(billable), teacher_id)


def _sync_where(session: Session, query) -> None:
    timetable.lock(session)
    session.flush()
    for enrolment in session.scalars(query.order_by(Enrolment.created_at, Enrolment.id)).all():
        sync(session, enrolment)


def publish_terms(session: Session) -> None:
    """`school.term_changed` for every term whose state differs from the last published,
    also those nobody is enrolled in."""
    timetable.lock(session)
    session.flush()
    rows = session.execute(
        select(Term, SchoolYear.name)
        .join(SchoolYear, SchoolYear.id == Term.year_id)
        .order_by(Term.starts_on, Term.id)
    ).all()
    for term, year_name in rows:
        state = to_jsonable_python(
            {
                "term_id": term.id,
                "year_name": year_name,
                "number": term.number,
                "start": term.starts_on,
                "end": term.ends_on,
            }
        )
        if term.published == state:
            continue
        term.published = state
        term.event_version = (term.event_version or 0) + 1
        session.flush()
        outbox.publish(
            session, "school.term_changed", {**state, "version": term.event_version}
        )


def sync_all(session: Session) -> None:
    """The `sync-lessons` job: also makes the lessons of enrolments older than lessons."""
    publish_terms(session)
    _sync_where(session, select(Enrolment))


def sync_year(session: Session, year_id: uuid.UUID) -> None:
    """After a change of a year's terms, breaks or prices."""
    publish_terms(session)
    terms = select(Term.id).where(Term.year_id == year_id)
    _sync_where(session, select(Enrolment).where(Enrolment.term_id.in_(terms)))


def sync_family(session: Session, family_id: uuid.UUID) -> None:
    """After a change of a family's or child's data that events carry."""
    students = select(Student.id).where(Student.family_id == family_id)
    _sync_where(session, select(Enrolment).where(Enrolment.student_id.in_(students)))


# --- closing a month ---------------------------------------------------------------------


def close_month(session: Session, month: str) -> dict:
    """Lock a month that has ended and is fully marked, and say what was taught in it."""
    timetable.lock(session)
    taught = month_taught(session, month)
    if session.get(MonthLock, month) is None:
        session.add(MonthLock(month=month))
        session.flush()
    return taught


def month_taught(session: Session, month: str) -> dict:
    """What was taught in a month that has ended and is fully marked; writes nothing."""
    bounds = lesson_rules.month_bounds(month)
    if bounds is None:
        raise ApiError(422, "invalid_request", "A month is YYYY-MM", fields=["path.month"])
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
