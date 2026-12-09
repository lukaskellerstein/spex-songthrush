"""The summer course: parents book a place and pay by card at once, with no invoice.
A week before the start, a course with fewer than 6 paid places is cancelled and the money
goes back to the cards."""
import logging
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from st_common import clock, events
from st_common.errors import AppError, not_found

from . import cards, invoicing
from .models import Child, Family, SummerBooking, SummerCourse

AGE_MIN, AGE_MAX = 7, 12
PLACES = 12
MINIMUM = 6
DECIDE_DAYS = 7
HOLD_MINUTES = 30  # a place is kept this long while the parent is on the card page

log = logging.getLogger("summer")


def age_on(born: date, day: date) -> int:
    return day.year - born.year - ((day.month, day.day) < (born.month, born.day))


def booked(db: Session, course_id: str) -> int:
    """Paid places: only these count towards the minimum."""
    return db.scalar(select(func.count()).select_from(SummerBooking).where(
        SummerBooking.course_id == course_id, SummerBooking.status == "booked"))


def taken(db: Session, course_id: str, ignore: str = "") -> int:
    """Paid places and places held for a payment that is under way."""
    return db.scalar(select(func.count()).select_from(SummerBooking).where(
        SummerBooking.course_id == course_id, SummerBooking.id != ignore,
        (SummerBooking.status == "booked")
        | ((SummerBooking.status == "paying") & (SummerBooking.held_until > clock.now()))))


def is_open(course: SummerCourse, today: date) -> bool:
    return course.price is not None and course.cancelled_on is None and today < course.start_date


def decide(db: Session, today: date) -> None:
    """Once, a week before the start (later if the system was off then, but never after the
    course has begun): does the course take place?"""
    invoicing.lock(db)
    for course in db.scalars(select(SummerCourse).where(
            SummerCourse.cancelled_on.is_(None), SummerCourse.confirmed_on.is_(None),
            SummerCourse.start_date <= today + timedelta(days=DECIDE_DAYS))).all():
        if today < course.start_date and booked(db, course.id) < MINIMUM:
            cancel(db, course, "too_few")
        else:
            course.confirmed_on = today


def _message(course: SummerCourse, booking: SummerBooking, **extra) -> dict:
    return {"family_id": booking.family_id, "child_name": booking.child_name, "amount": booking.amount,
            "first_day": course.start_date.isoformat(), "last_day": course.end_date.isoformat(),
            "start": course.start_time, "end": course.end_time, "room": course.room,
            "building": course.building, **extra}


def _give_back(db: Session, course: SummerCourse, booking: SummerBooking, reason: str) -> None:
    """Note that the money must go back and tell the parent. `send_refunds` moves it."""
    booking.status = "refund_due"
    events.publish(db, "billing.summer_course.booking_cancelled", _message(course, booking, reason=reason))


def cancel(db: Session, course: SummerCourse, reason: str) -> None:
    course.cancelled_on, course.cancel_reason = clock.today(), reason
    for booking in db.scalars(select(SummerBooking).where(
            SummerBooking.course_id == course.id, SummerBooking.status == "booked")).all():
        _give_back(db, course, booking, reason)
    events.publish(db, "billing.summer_course.cancelled", {"id": course.id})


def send_refunds(db: Session) -> None:
    """Call only after the cancellation is committed: money cannot be rolled back. A refund
    that fails stays due and is tried again by the next daily run."""
    invoicing.lock(db)
    for booking in db.scalars(select(SummerBooking).where(SummerBooking.status == "refund_due")).all():
        try:
            cards.provider().refund(booking.id, booking.amount)
        except Exception:
            log.exception("the refund of booking %s failed; it will be tried again", booking.id)
            continue
        booking.status, booking.refunded_on = "refunded", clock.today()


def daily(db: Session, today: date) -> None:
    decide(db, today)
    db.commit()
    send_refunds(db)


def start_booking(db: Session, family_id: str, course_id: str, child_id: str) -> SummerBooking:
    """Hold a place for the child while the parent pays."""
    invoicing.lock(db)
    course = db.get(SummerCourse, course_id)
    if not course:
        raise not_found("summer_course")
    child = db.get(Child, child_id)
    if not child or child.family_id != family_id or not db.get(Family, family_id):
        raise not_found("child")
    if not is_open(course, clock.today()):
        raise AppError("summer_course_closed")
    if child.birth_date is None:
        raise not_found("child")  # the date of birth has not arrived from the school yet
    age = age_on(child.birth_date, course.start_date)
    if not AGE_MIN <= age <= AGE_MAX:
        raise AppError("wrong_age", age=age, min=AGE_MIN, max=AGE_MAX)
    mine = db.scalars(select(SummerBooking).where(
        SummerBooking.course_id == course.id, SummerBooking.child_id == child.id,
        SummerBooking.status.in_(["paying", "booked"]))).all()
    if any(x.status == "booked" for x in mine):
        raise AppError("summer_already_booked")
    booking = mine[0] if mine else SummerBooking(course_id=course.id, family_id=family_id, child_id=child.id)
    if taken(db, course.id, ignore=booking.id or "") >= PLACES:
        raise AppError("summer_course_full")
    booking.child_name, booking.amount, booking.status = child.name, course.price, "paying"
    booking.held_until = clock.now() + timedelta(minutes=HOLD_MINUTES)
    db.add(booking)
    db.flush()
    return booking


def paid(db: Session, booking: SummerBooking) -> None:
    """The card provider took the money. If the place cannot be given any more, it goes back."""
    course = db.get(SummerCourse, booking.course_id)
    twice = db.scalar(select(SummerBooking.id).where(
        SummerBooking.course_id == course.id, SummerBooking.child_id == booking.child_id,
        SummerBooking.status == "booked", SummerBooking.id != booking.id).limit(1))
    booking.paid_on = clock.today()
    if course.cancelled_on:
        _give_back(db, course, booking, course.cancel_reason)
    elif clock.today() >= course.start_date or twice:
        _give_back(db, course, booking, "closed")
    elif taken(db, course.id, ignore=booking.id) >= PLACES:
        _give_back(db, course, booking, "full")  # the hold ran out and others took the places
    else:
        booking.status = "booked"
        events.publish(db, "billing.summer_course.booked", _message(course, booking))
