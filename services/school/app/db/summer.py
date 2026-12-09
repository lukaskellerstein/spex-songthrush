"""The summer course: publish, hold and book places, decide, cancel (specs/003-summer-course).

Places and the timetable change under the one timetable lock, so that the last place and the
hall are given away once."""

import uuid
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db import concerts, publish, timetable
from app.db.applications import _child
from app.db.models import (
    ClosedDay,
    Contact,
    Family,
    Room,
    Student,
    SummerBooking,
    SummerCourse,
    SummerSession,
    SummerSignup,
    Teacher,
    shared,
)
from app.domain import summer as rules
from app.domain import timetable as timetable_rules
from common import clock, events
from common.web import conflict, not_found

# What may still change once somebody holds or has booked a place.
CHANGEABLE_LATER = {
    "name_cs",
    "name_en",
    "description_cs",
    "description_en",
    "price",
    "teacher_id",
}
SCHEDULE = {"first_day", "start", "minutes", "room_id", "teacher_id"}


def last_day(course: SummerCourse) -> date:
    return rules.days(course.first_day)[-1]


def ends(course: SummerCourse) -> str:
    start = datetime.combine(course.first_day, course.start)
    return f"{start + timedelta(minutes=course.minutes):%H:%M}"


def bookings_of(session: Session, course_id: uuid.UUID) -> list[SummerBooking]:
    query = select(SummerBooking).where(SummerBooking.course_id == course_id)
    return list(session.scalars(query))


def places_taken(session: Session, course_id: uuid.UUID) -> int:
    return rules.places_taken(
        ((b.state, b.hold_until) for b in bookings_of(session, course_id)), clock.now()
    )


def hall(session: Session) -> uuid.UUID:
    found = session.scalar(select(Room.id).where(Room.is_hall).limit(1))
    if found is None:
        raise conflict("no_hall")
    return found


# The course and its mornings


def _check_room(session: Session, course: SummerCourse) -> Room:
    room = session.get(Room, course.room_id)
    if room is None or (course.teacher_id and session.get(Teacher, course.teacher_id) is None):
        raise conflict("unknown_teacher_or_room")
    if course.max_children > room.capacity:
        raise conflict("room_too_small")
    return room


def _check_free(session: Session, course: SummerCourse) -> None:
    """The room and the teacher on all five mornings. Opening hours and the teacher's weekly
    hours describe term time and are not asked (research S6)."""
    assert course.teacher_id
    room = _check_room(session, course)
    days = rules.days(course.first_day)
    own = list(
        session.scalars(select(SummerSession.id).where(SummerSession.course_id == course.id))
    )
    existing = timetable.bookings(session, days, ignore=own) + concerts.bookings(session, days)
    for day in days:
        morning = timetable_rules.Booking(
            day=day,
            start=course.start,
            minutes=course.minutes,
            teacher=course.teacher_id,
            room=room.id,
            building=room.building_id,
            students=frozenset(),
        )
        timetable.refuse(timetable_rules.clash(morning, existing))


def _write_sessions(session: Session, course: SummerCourse) -> None:
    session.execute(delete(SummerSession).where(SummerSession.course_id == course.id))
    session.flush()
    assert course.teacher_id
    for day in rules.days(course.first_day):
        session.add(
            SummerSession(
                course_id=course.id,
                day=day,
                teacher_id=course.teacher_id,
                room_id=course.room_id,
                start=course.start,
                minutes=course.minutes,
            )
        )
    session.flush()


def create(session: Session, values: dict[str, Any]) -> SummerCourse:
    if values.get("room_id") is None:
        values["room_id"] = hall(session)
    course = SummerCourse(**values, state="draft")
    _check_room(session, course)
    session.add(course)
    session.flush()
    return course


def change(session: Session, course: SummerCourse, values: dict[str, Any]) -> None:
    timetable.lock(session)
    if course.state == "cancelled":
        raise conflict("course_cancelled")
    changed = {k for k, v in values.items() if getattr(course, k) != v}
    if bookings_of(session, course.id) and changed - CHANGEABLE_LATER:
        raise conflict("has_bookings")
    for key in changed:
        setattr(course, key, values[key])
    if course.min_age > course.max_age or course.min_children > course.max_children:
        raise conflict("limits_wrong")
    _check_room(session, course)
    if course.state == "draft":
        return
    if course.price is None:
        raise conflict("price_missing")
    if course.teacher_id is None:
        raise conflict("teacher_missing")
    if changed & {"first_day", "start"} and clock.now() >= rules.decide_at(
        course.first_day, course.start
    ):
        raise conflict("too_late")
    if changed & SCHEDULE:
        _check_free(session, course)
        _write_sessions(session, course)


def odd_days(session: Session, course: SummerCourse) -> list[str]:
    """Weekends and days the office has entered as closed."""
    days = rules.days(course.first_day)
    closed = set(session.scalars(select(ClosedDay.day).where(ClosedDay.day.in_(days))))
    return [f"{d.day}. {d.month}." for d in days if d.weekday() >= 5 or d in closed]


def publish_course(session: Session, course: SummerCourse, accept_warnings: bool) -> None:
    timetable.lock(session)
    if course.state != "draft":
        raise conflict("not_a_draft")
    if course.price is None:
        raise conflict("price_missing")
    if course.teacher_id is None:
        raise conflict("teacher_missing")
    if clock.now() >= rules.decide_at(course.first_day, course.start):
        raise conflict("too_late")
    _check_free(session, course)
    if (found := odd_days(session, course)) and not accept_warnings:
        raise conflict("check_days", days=found)
    course.state, course.published_at = "published", clock.now()
    _write_sessions(session, course)


# Places


def hold(
    session: Session,
    course: SummerCourse,
    family: Family,
    *,
    student_id: uuid.UUID | None,
    child_name: str | None,
    birth_date: date | None,
    photo_consent: bool,
) -> SummerBooking:
    timetable.lock(session)
    session.refresh(course)
    now = clock.now()
    if not rules.booking_open(course.state, course.first_day, course.start, now):
        raise conflict("booking_closed")
    student = None
    if student_id:
        student = session.get(Student, student_id)
        if student is None or student.family_id != family.id:
            raise not_found()
        birth_date = student.birth_date
    assert birth_date
    if not rules.age_fits(birth_date, course.first_day, course.min_age, course.max_age):
        raise conflict("age_outside_range")
    if student is None:
        assert child_name
        known = set(session.scalars(select(Student.id).where(Student.family_id == family.id)))
        student = _child(session, family, child_name, birth_date, "")
        if student.id not in known:
            student.photo_consent = photo_consent
            publish.family_changed(session, family)
    for booking in bookings_of(session, course.id):
        if booking.state == "held" and booking.hold_until and booking.hold_until <= now:
            booking.state = "lapsed"
    session.flush()
    live = session.scalar(
        select(SummerBooking).where(
            SummerBooking.course_id == course.id,
            SummerBooking.student_id == student.id,
            SummerBooking.state.in_(("held", "booked")),
        )
    )
    if live:
        if live.state == "booked":
            raise conflict("already_booked")
        return live  # the same place, for the time that is left
    if places_taken(session, course.id) >= course.max_children:
        raise conflict("course_full")
    booking = SummerBooking(
        course_id=course.id,
        student_id=student.id,
        family_id=family.id,
        state="held",
        hold_until=now + rules.HOLD,
    )
    session.add(booking)
    if family.left_on:
        family.left_on = None
        publish.family_changed(session, family)
    session.flush()
    return booking


def _refund_due(
    session: Session, booking: SummerBooking, payment_id: object, reason: str, who: str
) -> None:
    events.publish(
        session,
        shared,
        "summer_refund_due",
        {"booking_id": booking.id, "payment_id": payment_id, "reason": reason, "by": who},
    )


def _booked_event(session: Session, booking: SummerBooking, course: SummerCourse) -> None:
    student = session.get(Student, booking.student_id)
    room = session.get(Room, course.room_id)
    assert student and room
    events.publish(
        session,
        shared,
        "summer_booked",
        {
            "booking_id": booking.id,
            "payment_id": booking.payment_id,
            "family_id": booking.family_id,
            "child": student.name,
            "name_cs": course.name_cs,
            "name_en": course.name_en,
            "first_day": course.first_day,
            "last_day": last_day(course),
            "start": f"{course.start:%H:%M}",
            "end": ends(course),
            "room": room.name,
            "amount": booking.amount,
            "decide_on": course.first_day - rules.DECIDED_BEFORE,
        },
    )


def _refused_event(
    session: Session,
    booking: SummerBooking,
    course: SummerCourse,
    amount: int,
    reason: str,
    payment_id: object,
) -> None:
    student = session.get(Student, booking.student_id)
    assert student
    events.publish(
        session,
        shared,
        "summer_booking_refused",
        {
            "booking_id": booking.id,
            "payment_id": payment_id,
            "family_id": booking.family_id,
            "child": student.name,
            "name_cs": course.name_cs,
            "name_en": course.name_en,
            "amount": amount,
            "reason": reason,
        },
    )


def _recreate(session: Session, data: dict[str, Any]) -> SummerBooking | None:
    """After a restore: a paid place, family or child the backup did not have yet (research S7).
    None when it cannot be placed; billing then shows the payment to the office."""
    course = session.get(SummerCourse, uuid.UUID(data["course_id"]))
    snapshot = data["snapshot"]
    if course is None or not snapshot.get("birth_date"):
        return None
    family_id, student_id = uuid.UUID(data["family_id"]), uuid.UUID(snapshot["student_id"])
    family = session.get(Family, family_id)
    if family is None:
        if session.scalar(select(Contact.id).where(Contact.email == snapshot["email"])):
            return None
        family = Family(id=family_id, language=snapshot["language"], came_for_summer=True)
        session.add(family)
        session.flush()
        session.add(
            Contact(
                family_id=family_id,
                name=snapshot["contact_name"],
                email=snapshot["email"],
                phone=snapshot["phone"],
            )
        )
    elif family.erased_at:
        return None
    if session.get(Student, student_id) is None:
        session.add(
            Student(
                id=student_id,
                family_id=family_id,
                name=snapshot["child"],
                birth_date=date.fromisoformat(snapshot["birth_date"]),
            )
        )
        session.flush()
    booking = SummerBooking(
        id=uuid.UUID(data["booking_id"]),
        course_id=course.id,
        student_id=student_id,
        family_id=family_id,
        state="lapsed",
    )
    session.add(booking)
    publish.family_changed(session, family)
    return booking


def apply_payment(session: Session, data: dict[str, Any]) -> None:
    """A successful card payment. Telling it again changes nothing."""
    timetable.lock(session)
    booking = session.get(SummerBooking, uuid.UUID(data["booking_id"])) or _recreate(session, data)
    if booking is None:
        return
    payment_id, amount = uuid.UUID(data["payment_id"]), data["amount"]
    if booking.payment_id == payment_id:
        return
    course = session.get(SummerCourse, booking.course_id)
    assert course
    if booking.payment_id is not None:
        _refund_due(session, booking, payment_id, "no_place", "system")
        _refused_event(session, booking, course, amount, "paid_twice", payment_id)
        return
    now = clock.now()
    held = booking.state == "held" and booking.hold_until is not None and booking.hold_until > now
    reason = None
    if course.state == "cancelled":
        reason = "course_cancelled"
    elif not held:
        others = [b for b in bookings_of(session, course.id) if b.id != booking.id]
        again = any(
            b.student_id == booking.student_id and b.state in ("held", "booked") for b in others
        )
        taken = rules.places_taken(((b.state, b.hold_until) for b in others), now)
        if again or taken >= course.max_children:
            reason = "no_place"
    booking.payment_id, booking.amount = payment_id, amount
    booking.paid_at = datetime.fromisoformat(data["paid_at"])
    booking.hold_until = None
    if reason:
        booking.state, booking.closed_at = "refused", now
        _refund_due(session, booking, payment_id, reason, "system")
        _refused_event(session, booking, course, amount, reason, payment_id)
    else:
        booking.state = "booked"
        session.flush()
        _booked_event(session, booking, course)


def payment_failed(session: Session, booking_id: uuid.UUID) -> None:
    timetable.lock(session)
    booking = session.get(SummerBooking, booking_id)
    if booking and booking.state == "held":
        booking.state = "lapsed"


def give_up(session: Session, booking: SummerBooking, who: str) -> None:
    timetable.lock(session)
    session.refresh(booking)
    course = session.get(SummerCourse, booking.course_id)
    assert course
    if booking.state != "booked":
        raise conflict("not_booked")
    if not rules.can_give_up(booking.state, course.first_day, course.start, clock.now()):
        raise conflict("too_late")
    booking.state, booking.closed_at = "given_up", clock.now()
    _refund_due(session, booking, booking.payment_id, "given_up", who)


def refunded(session: Session, data: dict[str, Any]) -> None:
    """Billing says a payment holds no place any more. Usually the school asked for it; after a
    restore this is how a later giving up or cancellation is learnt again (research S7)."""
    timetable.lock(session)
    booking = session.get(SummerBooking, uuid.UUID(data["booking_id"]))
    if booking is None:
        return
    payment_id = uuid.UUID(data["payment_id"])
    state = {"given_up": "given_up", "no_place": "refused"}.get(data["reason"], "cancelled")
    if booking.payment_id is None:
        booking.payment_id = payment_id
    elif booking.payment_id != payment_id:
        return
    if booking.state in ("held", "booked", "lapsed"):
        booking.state, booking.closed_at, booking.hold_until = state, clock.now(), None
    course = session.get(SummerCourse, booking.course_id)
    assert course
    if data["reason"] == "course_cancelled" and course.state != "cancelled":
        cancel(session, course, "school", "system")


# Deciding and cancelling


def cancel(session: Session, course: SummerCourse, reason: str, who: str) -> None:
    """Frees the hall and the teacher, sends every payment back and tells each family once."""
    timetable.lock(session)
    now = clock.now()
    course.state, course.cancelled_at, course.cancel_reason = "cancelled", now, reason
    session.execute(delete(SummerSession).where(SummerSession.course_id == course.id))
    families: dict[uuid.UUID, list[dict[str, Any]]] = {}
    for booking in bookings_of(session, course.id):
        if booking.state == "held":
            # A payment still to come is sent straight back.
            booking.state, booking.hold_until = "lapsed", None
        elif booking.state == "booked":
            booking.state, booking.closed_at = "cancelled", now
            _refund_due(session, booking, booking.payment_id, "course_cancelled", who)
            student = session.get(Student, booking.student_id)
            assert student
            families.setdefault(booking.family_id, []).append(
                {"name": student.name, "amount": booking.amount}
            )
    shared.record(session, who, "summer_course_cancelled", course.id, None, {"reason": reason})
    events.publish(
        session,
        shared,
        "summer_course_cancelled",
        {
            "course_id": course.id,
            "name_cs": course.name_cs,
            "name_en": course.name_en,
            "first_day": course.first_day,
            "last_day": last_day(course),
            "families": [{"family_id": f, "children": c} for f, c in families.items()],
        },
    )


def undecided(session: Session) -> list[tuple[uuid.UUID, datetime]]:
    """Published courses whose decision time has come."""
    query = select(SummerCourse).where(SummerCourse.state == "published")
    return [
        (c.id, at)
        for c in session.scalars(query)
        if (at := rules.decide_at(c.first_day, c.start)) <= clock.now()
    ]


def decide(session: Session, course_id: uuid.UUID, paid: list[dict[str, Any]]) -> None:
    """`paid` is billing's word on the payments made by the decision time, so that one whose
    news is still on the way counts too (research S3)."""
    timetable.lock(session)
    course = session.get(SummerCourse, course_id, with_for_update=True)
    if course is None or course.state != "published":
        return
    at = rules.decide_at(course.first_day, course.start)
    if clock.now() < at:
        return
    for payment in paid:
        apply_payment(session, payment)
    session.flush()
    children = sum(
        1
        for b in bookings_of(session, course.id)
        if b.state == "booked" and b.paid_at and b.paid_at <= at
    )
    course.decided_at = clock.now()
    if rules.enough(children, course.min_children):
        course.state = "going_ahead"
    else:
        cancel(session, course, "too_few", "system")


# Visitors


def sign_up(session: Session, values: dict[str, Any]) -> None:
    signup = SummerSignup(**values, submitted_at=clock.now())
    session.add(signup)
    session.flush()
    events.publish(
        session,
        shared,
        "summer_signup_submitted",
        {"signup_id": signup.id, "email": signup.email, "language": signup.language},
    )


def confirm_signup(session: Session, signup_id: uuid.UUID) -> dict[str, Any]:
    """The address is proven: join its family, or make one. Asking again returns the same."""
    signup = session.get(SummerSignup, signup_id, with_for_update=True)
    if signup is None:
        raise not_found()
    if signup.family_id is None:
        contact = session.scalar(select(Contact).where(Contact.email == signup.email))
        if contact:
            family = session.get(Family, contact.family_id)
            assert family
            family.left_on = None
        else:
            family = Family(language=signup.language, came_for_summer=True)
            session.add(family)
            session.flush()
            session.add(
                Contact(
                    family_id=family.id,
                    name=signup.contact_name,
                    email=signup.email,
                    phone=signup.phone,
                )
            )
        signup.family_id, signup.confirmed_at = family.id, clock.now()
        publish.family_changed(session, family)
    family = session.get(Family, signup.family_id)
    contact = session.scalar(select(Contact).where(Contact.email == signup.email))
    assert family and contact
    return {
        "family_id": str(family.id),
        "email": signup.email,
        "name": contact.name,
        "language": family.language,
        "course_id": str(signup.course_id),
    }


def hold_for_payment(session: Session, booking_id: uuid.UUID, family_id: uuid.UUID) -> dict:
    """What billing needs to take the money for a held place."""
    booking = session.get(SummerBooking, booking_id)
    if booking is None or booking.family_id != family_id:
        raise not_found()
    course = session.get(SummerCourse, booking.course_id)
    student = session.get(Student, booking.student_id)
    family = session.get(Family, family_id)
    contact = session.scalar(
        select(Contact).where(Contact.family_id == family_id).order_by(Contact.email)
    )
    assert course and student and family and contact
    now = clock.now()
    if (
        booking.state != "held"
        or not booking.hold_until
        or booking.hold_until <= now
        or not rules.booking_open(course.state, course.first_day, course.start, now)
    ):
        raise conflict("hold_lapsed")
    return {
        "course_id": str(course.id),
        "amount": course.price,
        "hold_until": booking.hold_until.isoformat(),
        "snapshot": {
            "student_id": str(student.id),
            "child": student.name,
            "birth_date": student.birth_date.isoformat(),
            "contact_name": contact.name,
            "email": contact.email,
            "phone": contact.phone,
            "language": family.language,
            "name_cs": course.name_cs,
            "name_en": course.name_en,
            "first_day": course.first_day.isoformat(),
        },
    }
