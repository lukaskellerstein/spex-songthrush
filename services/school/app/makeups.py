"""Make-up times and bookings, and the money back for what was never made up."""

import uuid
from datetime import date, time

from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from songthrush_common import clock, outbox
from songthrush_common.errors import ApiError

from . import joining, lesson_rules, lessons, rules, timetable
from .models import (
    Course,
    Enrolment,
    Family,
    FamilyBlock,
    Lesson,
    LessonStudent,
    MakeupTime,
    Price,
    Refund,
    Room,
    SchoolBreak,
    Student,
    Term,
)


def check_future_teaching_day(session: Session, day: date, start: time) -> None:
    """For a new make-up time and a moved lesson: ahead of now, in a term, no holiday and
    no break."""
    if lesson_rules.has_started(day, start, clock.now()):
        raise ApiError(422, "date_in_past", "The time would be in the past")
    in_break = session.scalar(
        select(SchoolBreak.id)
        .where(SchoolBreak.starts_on <= day, SchoolBreak.ends_on >= day)
        .limit(1)
    )
    in_term = session.scalar(
        select(Term.id).where(Term.starts_on <= day, Term.ends_on >= day).limit(1)
    )
    if not in_term or in_break or day in rules.public_holidays(day.year):
        raise ApiError(422, "not_teaching_day", "Outside the terms, a holiday or a break")


def blocked(session: Session, family_id: uuid.UUID) -> bool:
    block = session.get(FamilyBlock, family_id)
    return block is not None and block.blocked


# --- the times a teacher offers ----------------------------------------------------------


def offer_time(
    session: Session,
    *,
    teacher_id: uuid.UUID,
    room_id: uuid.UUID,
    day: date,
    start: time,
    minutes: int,
) -> MakeupTime:
    """Checked like any lesson, the course apart: its equipment is checked at booking."""
    timetable.lock(session)
    check_future_teaching_day(session, day, start)
    lessons.check_open(session, day)
    timetable.place(
        session,
        None,
        teacher_id=teacher_id,
        room_id=room_id,
        start=start,
        minutes=minutes,
        dates=[day],
        new_lesson=True,
    )
    offered = MakeupTime(
        teacher_id=teacher_id,
        room_id=room_id,
        date=day,
        starts_at=start,
        minutes=minutes,
        status="open",
    )
    session.add(offered)
    session.flush()
    return offered


def bookable_times(
    session: Session, lesson: Lesson, enrolment: Enrolment, term: Term
) -> list[MakeupTime]:
    """Open times that would do for this missed lesson, of the child's own teacher on the
    time's date."""
    course = session.get(Course, lesson.course_id)
    past, current = timetable.history_of(session, enrolment)
    times = session.scalars(
        select(MakeupTime)
        .where(
            MakeupTime.status == "open",
            MakeupTime.minutes == lesson.minutes,
            MakeupTime.date >= clock.today(),
            MakeupTime.date <= term.ends_on,
        )
        .order_by(MakeupTime.date, MakeupTime.starts_at)
    )
    return [
        t
        for t in times
        if t.teacher_id == lesson_rules.slot_on(t.date, past, current).teacher_id
        and lesson_rules.in_time(t.date, t.starts_at, clock.now())
        and rules.room_suits(course, session.get(Room, t.room_id))
    ]


def withdraw_times(
    session: Session, first: date, last: date, teacher_id: uuid.UUID | None
) -> int:
    """Take back the open times of these days, of one teacher or of all."""
    query = select(MakeupTime).where(
        MakeupTime.status == "open", MakeupTime.date >= first, MakeupTime.date <= last
    )
    if teacher_id is not None:
        query = query.where(MakeupTime.teacher_id == teacher_id)
    times = session.scalars(query).all()
    for offered in times:
        offered.status = "withdrawn"
    session.flush()
    return len(times)


# --- booking -----------------------------------------------------------------------------


def _own_lesson(session: Session, family: Family, lesson_id: uuid.UUID):
    """The lesson and the family's child in it, else 404."""
    found = session.execute(
        select(Lesson, LessonStudent)
        .join(LessonStudent, LessonStudent.lesson_id == Lesson.id)
        .join(Student, Student.id == LessonStudent.student_id)
        .where(Lesson.id == lesson_id, Student.family_id == family.id)
        .limit(1)
    ).first()
    if found is None:
        raise ApiError(404, "lesson_not_found", "No such lesson")
    return found


def book(session: Session, family: Family, lesson_id: uuid.UUID, time_id: uuid.UUID) -> Lesson:
    """Book an offered time as the make-up of a missed lesson of the family's child."""
    timetable.lock(session)
    missed, entry = _own_lesson(session, family, lesson_id)
    joining.must_be_active(family)
    if blocked(session, family.id):
        raise ApiError(409, "family_blocked", "The family cannot book make-up lessons")
    everything = lessons.sources(session, [entry.student_id])
    source = everything.get(missed.id)
    if source is None or not lesson_rules.can_book(source[0], [s for s, _ in everything.values()]):
        raise ApiError(409, "no_entitlement", "This lesson gives no make-up lesson")
    enrolment = session.get(Enrolment, entry.enrolment_id)
    offered = session.get(MakeupTime, time_id)
    if (
        offered is None
        or offered.teacher_id != timetable.slot_on(session, enrolment, offered.date).teacher_id
        or offered.minutes != missed.minutes
    ):
        raise ApiError(404, "makeup_time_not_found", "No such make-up time")
    if offered.status != "open":
        raise ApiError(409, "makeup_time_taken", "The time is no longer free")
    if not lesson_rules.in_time(offered.date, offered.starts_at, clock.now()):
        raise ApiError(409, "too_late", "Less than 24 hours ahead")
    term = session.get(Term, missed.term_id)
    if offered.date > term.ends_on:
        raise ApiError(422, "makeup_after_term", "After the end of the term")
    check_future_teaching_day(session, offered.date, offered.starts_at)
    lessons.check_open(session, offered.date)
    course = session.get(Course, missed.course_id)
    timetable.place(
        session,
        timetable.Needs(course.kind, course.instrument, course.size_limit),
        teacher_id=offered.teacher_id,
        room_id=offered.room_id,
        start=offered.starts_at,
        minutes=offered.minutes,
        dates=[offered.date],
        student_ids=[entry.student_id],
        new_lesson=True,
        ignore_makeup_time=offered.id,
    )
    lesson = Lesson(
        id=uuid.uuid4(),
        kind="individual",
        origin="makeup",
        course_id=missed.course_id,
        term_id=missed.term_id,
        enrolment_id=enrolment.id,
        teacher_id=offered.teacher_id,
        room_id=offered.room_id,
        date=offered.date,
        starts_at=offered.starts_at,
        minutes=offered.minutes,
        status="scheduled",
        source_lesson_id=missed.id,
        makeup_time_id=offered.id,
    )
    offered.status = "booked"
    session.add(lesson)
    session.flush()
    session.add(
        LessonStudent(lesson_id=lesson.id, student_id=entry.student_id, enrolment_id=enrolment.id)
    )
    session.flush()
    shown = lessons.row(session, lesson)
    outbox.publish(
        session,
        "school.makeup_booked",
        {
            "family_id": family.id,
            "student_name": session.get(Student, entry.student_id).name,
            "teacher_name": shown["teacher_name"],
            "starts_at": lessons.starts_iso(lesson),
            "room": shown["room"],
            "building": shown["building"],
        },
    )
    return lesson


def cancel_booking(session: Session, family: Family, lesson_id: uuid.UUID) -> Lesson:
    """The parent gives a booking up at least 24 hours before; the time is free again."""
    timetable.lock(session)
    lesson, _ = _own_lesson(session, family, lesson_id)
    if lesson.origin != "makeup":
        raise ApiError(404, "lesson_not_found", "Not a make-up lesson")
    lessons.check_open(session, lesson.date)
    if lesson.status == "cancelled":
        raise ApiError(409, "lesson_cancelled", "The lesson is cancelled")
    if not lesson_rules.in_time(lesson.date, lesson.starts_at, clock.now()):
        raise ApiError(409, "too_late", "Less than 24 hours ahead")
    lessons.cancel(session, lesson, "parent")
    return lesson


# --- money back --------------------------------------------------------------------------


def refunds_due(session: Session) -> None:
    """The `refunds-due` job: `school.refund_due` once for each lesson never made up.

    Individual lessons cancelled by the teacher or the school, after their term. A lesson
    waits while its make-up is not marked or the course has no price. A make-up marked
    excused does not count, and a lesson from the day its enrolment ended gives nothing.
    """
    timetable.lock(session)
    rows = session.execute(
        select(Lesson, LessonStudent, Term)
        .join(LessonStudent, LessonStudent.lesson_id == Lesson.id)
        .join(Term, Term.id == Lesson.term_id)
        .join(Student, Student.id == LessonStudent.student_id)
        .join(Family, Family.id == Student.family_id)
        .join(Enrolment, Enrolment.id == LessonStudent.enrolment_id)
        .where(
            Family.erased_at.is_(None),
            Enrolment.end_date.is_(None) | (Lesson.date < Enrolment.end_date),
            Lesson.kind == "individual",
            Lesson.origin == "regular",
            Lesson.status == "cancelled",
            Lesson.cancelled_by.in_(("teacher", "school")),
            Term.ends_on < clock.today(),
            ~exists().where(Refund.lesson_id == Lesson.id),
        )
        .order_by(Lesson.date, Lesson.starts_at, Lesson.id)
    ).all()
    for lesson, entry, term in rows:
        booking = lessons.booking_of(session, lesson.id)
        marks = [e.mark for e in lessons.students_of(session, booking.id)] if booking else []
        if lesson_rules.refund_state(marks) != "due":
            continue
        price = session.get(Price, (term.year_id, lesson.course_id))
        if price is None:
            continue
        enrolment = session.get(Enrolment, entry.enrolment_id)
        weekday = enrolment.billing_weekday
        if weekday is None:
            weekday = enrolment.weekday
        total = len(timetable.weekly_dates(session, term, weekday, term.starts_on))
        if total == 0:
            continue
        student = session.get(Student, entry.student_id)
        family = session.get(Family, student.family_id)
        course = session.get(Course, lesson.course_id)
        refund = Refund(
            id=uuid.uuid4(),
            lesson_id=lesson.id,
            family_id=family.id,
            student_id=student.id,
            term_id=term.id,
            amount=lesson_rules.refund_amount(price.amount, total),
        )
        session.add(refund)
        session.flush()
        outbox.publish(
            session,
            "school.refund_due",
            {
                "refund_id": refund.id,
                "lesson_id": lesson.id,
                "enrolment_id": entry.enrolment_id,
                "family_id": family.id,
                "student_name": student.name,
                "course_name": joining.course_name(course, course.instrument, family.language),
                "course_name_cs": course.name_cs,
                "course_name_en": course.name_en,
                "lesson_date": lesson.date,
                "amount": refund.amount,
                "term_id": term.id,
            },
        )