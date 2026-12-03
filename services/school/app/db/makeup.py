"""Offered times, bookings and what they give back (FR-022 to FR-024)."""

import uuid
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db import timetable
from app.db.models import (
    Course,
    Enrolment,
    Excuse,
    FamilyBlock,
    Lesson,
    MakeupBooking,
    MakeupExpiry,
    MakeupOffer,
    Participant,
    Room,
    Student,
    Teacher,
    Term,
    shared,
)
from app.domain import attendance, makeup
from app.domain import timetable as rules
from common import clock, events
from common.web import conflict


def missed(participant: Participant, lesson: Lesson) -> makeup.Missed:
    return makeup.Missed(
        id=participant.id,
        mark=participant.mark,
        individual=lesson.enrolment_id is not None,
        kind=lesson.kind,
        course=lesson.course_id,
        term=lesson.term_id,
    )


def bookings_of(session: Session, student_id: uuid.UUID) -> list[makeup.Booking]:
    rows = session.execute(
        select(MakeupBooking, Participant.mark, Lesson.course_id, Lesson.term_id)
        .join(Participant, Participant.id == MakeupBooking.original_id)
        .join(Lesson, Lesson.id == Participant.lesson_id)
        .where(MakeupBooking.student_id == student_id)
    ).all()
    return [
        makeup.Booking(
            original=booking.original_id,
            state=booking.state,
            original_mark=mark or "",
            course=course,
            term=term,
        )
        for booking, mark, course, term in rows
    ]


def missed_lessons(session: Session, student_id: uuid.UUID) -> list[tuple[Participant, Lesson]]:
    """The student's lessons with a mark that may give a right, in terms not yet over."""
    rows = session.execute(
        select(Participant, Lesson)
        .join(Lesson, Lesson.id == Participant.lesson_id)
        .join(Term, Term.id == Lesson.term_id)
        .where(
            Participant.student_id == student_id,
            Participant.mark.in_((*makeup.CANCELLED, "excused")),
            Term.last_day >= clock.today(),
        )
        .order_by(Lesson.starts_at)
    )
    return [(p, x) for p, x in rows]


def _teacher_of(session: Session, original: Lesson) -> uuid.UUID:
    """The child's own teacher now."""
    enrolment = session.get(Enrolment, original.enrolment_id)
    return enrolment.teacher_id if enrolment and enrolment.teacher_id else original.teacher_id


def offers_for(session: Session, original: Lesson) -> list[MakeupOffer]:
    """Same teacher, same length, same term, at least 24 hours ahead, a suitable room."""
    course = session.get(Course, original.course_id)
    assert course
    now = clock.now()
    query = (
        select(MakeupOffer, Room)
        .join(Room, Room.id == MakeupOffer.room_id)
        .where(
            MakeupOffer.state == "free",
            MakeupOffer.teacher_id == _teacher_of(session, original),
            MakeupOffer.minutes == original.minutes,
            MakeupOffer.term_id == original.term_id,
        )
        .order_by(MakeupOffer.day, MakeupOffer.start)
    )
    return [
        offer
        for offer, room in session.execute(query)
        if attendance.in_time(clock.prague_instant(offer.day, offer.start), now)
        and not rules.room_rule(course.instrument, timetable.room_properties(room), 1)
    ]


def is_blocked(session: Session, family_id: uuid.UUID) -> bool:
    block = session.get(FamilyBlock, family_id)
    return bool(block and block.blocked)


def book(
    session: Session, participant: Participant, offer_id: uuid.UUID
) -> tuple[MakeupBooking, Lesson]:
    timetable.lock(session)
    original = session.get(Lesson, participant.lesson_id)
    student = session.get(Student, participant.student_id)
    assert original and student
    if is_blocked(session, student.family_id):
        raise conflict("family_blocked")
    reason = makeup.refusal(missed(participant, original), bookings_of(session, student.id))
    if reason:
        raise conflict(reason)
    offer = session.get(MakeupOffer, offer_id)
    if offer is None or offer.id not in {o.id for o in offers_for(session, original)}:
        raise conflict("offer_not_available")
    course = session.get(Course, original.course_id)
    teacher = session.get(Teacher, offer.teacher_id)
    assert course and teacher
    slot = timetable.Slot(offer.teacher_id, offer.room_id, offer.start)
    timetable.check(
        session,
        course,
        slot,
        [offer.day],
        students=[student.id],
        ignore=[offer.id],
        minutes=offer.minutes,
    )
    offer.state = "booked"
    lesson = timetable.new_lesson(
        session,
        term_id=offer.term_id,
        course=course,
        slot=slot,
        day=offer.day,
        kind="makeup",
        minutes=offer.minutes,
    )
    timetable.add_participant(session, lesson, student.id, participant.enrolment_id)
    booking = MakeupBooking(
        offer_id=offer.id,
        original_id=participant.id,
        student_id=student.id,
        lesson_id=lesson.id,
        booked_at=clock.now(),
    )
    session.add(booking)
    session.flush()
    events.publish(
        session,
        shared,
        "makeup_booked",
        {
            "booking_id": booking.id,
            "family_id": student.family_id,
            "child": student.name,
            "course_cs": course.name_cs,
            "course_en": course.name_en,
            "teacher": teacher.name,
            "day": offer.day,
            "start": offer.start.strftime("%H:%M"),
        },
    )
    return booking, lesson


def cancel_by_parent(session: Session, booking: MakeupBooking) -> str:
    """In time: the lesson goes, the time is free again and the right returns."""
    timetable.lock(session)
    lesson = session.get(Lesson, booking.lesson_id) if booking.lesson_id else None
    if booking.state != "booked" or lesson is None or lesson.starts_at <= clock.now():
        raise conflict("booking_not_open")
    booking.state = makeup.after_parent_cancels(lesson.starts_at, clock.now())
    offer = session.get(MakeupOffer, booking.offer_id)
    assert offer
    if booking.state == "returned":
        booking.lesson_id = None
        session.flush()
        session.execute(delete(Participant).where(Participant.lesson_id == lesson.id))
        session.delete(lesson)
        session.flush()
        offer.state = "free"
    else:
        participant = session.scalar(select(Participant).where(Participant.lesson_id == lesson.id))
        assert participant
        participant.mark = "not_excused"
        session.add(Excuse(participant_id=participant.id, received_at=clock.now(), in_time=False))
    return booking.state


def follow_marks(session: Session, lesson: Lesson) -> None:
    """After a make-up lesson is marked or cancelled, its booking follows."""
    if lesson.kind != "makeup":
        return
    session.flush()
    booking = session.scalar(select(MakeupBooking).where(MakeupBooking.lesson_id == lesson.id))
    participant = session.scalar(select(Participant).where(Participant.lesson_id == lesson.id))
    if booking is None or participant is None:
        return
    in_time = session.scalar(select(Excuse.in_time).where(Excuse.participant_id == participant.id))
    booking.state = makeup.state_for(participant.mark, in_time)
    if booking.state == "returned":
        offer = session.get(MakeupOffer, booking.offer_id)
        assert offer
        # The teacher or school cancelled: that time is not offered again.
        offer.state = "withdrawn"


def report_expired(session: Session) -> int:
    """Once a term is over and an enrolment's lessons are marked: what was never made up."""
    done = select(MakeupExpiry.enrolment_id)
    query = (
        select(Enrolment, Term, Student)
        .join(Term, Term.id == Enrolment.term_id)
        .join(Student, Student.id == Enrolment.student_id)
        .where(
            Term.last_day < clock.today(),
            Enrolment.group_id.is_(None),
            Enrolment.id.not_in(done),
        )
    )
    reported = 0
    for enrolment, term, student in session.execute(query).all():
        rows = session.execute(
            select(Participant, Lesson)
            .join(Lesson, Lesson.id == Participant.lesson_id)
            .where(Participant.enrolment_id == enrolment.id, Lesson.state != "moved")
        ).all()
        if any(p.mark is None for p, _ in rows):
            continue  # wait for the marks
        originals = [missed(p, x) for p, x in rows if x.kind == "regular"]
        lost = makeup.never_made_up(originals, bookings_of(session, student.id))
        session.add(MakeupExpiry(enrolment_id=enrolment.id, reported_at=clock.now()))
        if lost:
            lost_ids = {m.id for m in lost}
            events.publish(
                session,
                shared,
                "makeup_expired",
                {
                    "term_id": term.id,
                    "enrolment_id": enrolment.id,
                    "family_id": student.family_id,
                    "lesson_ids": [x.id for p, x in rows if p.id in lost_ids],
                },
            )
            reported += 1
    return reported


def describe_offer(session: Session, offer: MakeupOffer) -> dict[str, Any]:
    teacher = session.get(Teacher, offer.teacher_id)
    room = session.get(Room, offer.room_id)
    assert teacher and room
    return {
        "id": offer.id,
        "teacher_id": offer.teacher_id,
        "teacher": teacher.name,
        "room_id": offer.room_id,
        "room": room.name,
        "day": offer.day,
        "start": offer.start,
        "minutes": offer.minutes,
        "state": offer.state,
    }
