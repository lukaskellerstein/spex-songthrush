"""The summer course. A place counts once the card money is in (billing says so);
a week before the start, too few children cancels the course."""
from datetime import date, datetime, time, timedelta

from sqlalchemy import func, select

from st_common import clock
from st_common.errors import ApiError, not_found
from st_common.events import emit

from . import joining, scheduling
from .models import Student, SummerBooking, SummerCourse

DAYS = 5
START, END = time(9), time(12)
CAPACITY, MINIMUM = 12, 6
AGE_MIN, AGE_MAX = 7, 12
NOTICE = timedelta(7)
HOLD = timedelta(minutes=30)  # to pay by card
DELIVERY = timedelta(minutes=5)  # a payment made in time may reach us a little later
UNPAID_PER_FAMILY = 4


def last_day(c: SummerCourse) -> date:
    return c.first_day + timedelta(DAYS - 1)


def _counting_ends(c: SummerCourse) -> datetime:
    """The end of the day a week before the start."""
    return datetime.combine(c.first_day - NOTICE + timedelta(1), time())


def is_open(c: SummerCourse) -> bool:
    if c.status == "open":
        return clock.now() < _counting_ends(c)
    return c.status == "going" and clock.today() < c.first_day


def create(s, first_day: date, room_id: str, price: int) -> SummerCourse:
    scheduling.lock(s)
    if first_day - NOTICE <= clock.today():
        raise ApiError("bad_dates")
    if price <= 0:
        raise ApiError("invalid", fields="price")
    room = scheduling.get_room(s, room_id)
    if not room.is_hall or room.capacity < CAPACITY:
        raise ApiError("room_unsuitable")
    # The building's opening hours do not apply: the school opens for the course.
    for n in range(DAYS):
        scheduling.check_clashes(s, first_day + timedelta(n), START, scheduling.minutes(END) - scheduling.minutes(START),
                                 room_id, "")
    c = SummerCourse(first_day=first_day, room_id=room_id, price=price, status="open")
    s.add(c)
    s.flush()
    return c


def _holds(booking_id: str | None):
    """Bookings that occupy a place, except the one asked about."""
    paying = (SummerBooking.status == "paying") & (SummerBooking.held_until > clock.now() - DELIVERY)
    return ((SummerBooking.status == "booked") | paying) & (SummerBooking.id != (booking_id or ""))


def free_places(s, c: SummerCourse, except_booking: str | None = None) -> int:
    s.flush()
    taken = s.scalar(select(func.count()).select_from(SummerBooking)
                     .where(SummerBooking.course_id == c.id, _holds(except_booking)))
    return CAPACITY - taken


def book(s, course_id: str, *, parent_name, email, phone, language, child_name, birth_date,
         family_id: str | None = None) -> SummerBooking:
    scheduling.lock(s)
    c = s.get(SummerCourse, course_id)
    if c is None:
        raise not_found()
    if not is_open(c):
        raise ApiError("summer_closed")
    if not date(1900, 1, 1) <= birth_date <= clock.today():
        raise ApiError("invalid", fields="birth_date")
    age = c.first_day.year - birth_date.year - ((c.first_day.month, c.first_day.day) < (birth_date.month, birth_date.day))
    if not AGE_MIN <= age <= AGE_MAX:
        raise ApiError("summer_age", age=age)
    family, student = joining.child_of(s, family_id=family_id, by_family=family_id is not None,
                                       parent_name=parent_name, email=email, phone=phone, language=language,
                                       child_name=child_name, birth_date=birth_date)
    b = s.scalar(select(SummerBooking).where(SummerBooking.course_id == c.id, SummerBooking.student_id == student.id,
                                             SummerBooking.status.in_(("paying", "booked"))))
    if b and b.status == "booked":
        raise ApiError("already_booked", 409)
    if free_places(s, c, b.id if b else None) < 1:
        raise ApiError("summer_full", 409)
    unpaid = s.scalar(select(func.count()).select_from(SummerBooking).join(Student).where(
        Student.family_id == family.id, SummerBooking.status == "paying", _holds(b.id if b else None)))
    if unpaid >= UNPAID_PER_FAMILY:
        raise ApiError("too_many_unpaid", 429)
    if b is None:
        b = SummerBooking(course_id=c.id, student_id=student.id, status="paying", created_at=clock.now())
        s.add(b)
    closes = _counting_ends(c) if c.status == "open" else datetime.combine(c.first_day, time())
    b.held_until = min(clock.now() + HOLD, closes)
    s.flush()
    emit(s, "summer.checkout", {"booking_id": b.id, "family_id": family.id, "family_name": family.name,
                                "email": family.email, "amount": c.price, "expires": b.held_until.isoformat()})
    return b


def _tell(s, type_: str, b: SummerBooking, c: SummerCourse, **extra) -> None:
    student = s.get(Student, b.student_id)
    emit(s, type_, {"booking_id": b.id, "family_id": student.family_id, "student_name": student.name,
                    "date": c.first_day, "last": last_day(c), "total": c.price, **extra})


def _give_back(s, b: SummerBooking, c: SummerCourse, reason: str) -> None:
    b.status = "returned"
    _tell(s, "summer.refund", b, c, reason=reason)


def paid(s, booking_id: str) -> None:
    scheduling.lock(s)
    b = s.get(SummerBooking, booking_id)
    if b is None:  # e.g. the family's data went meanwhile: there is nobody to give a place
        emit(s, "summer.refund", {"booking_id": booking_id, "family_id": None})
        return
    if b.status != "paying":
        return
    c = s.get(SummerCourse, b.course_id)
    if c.status == "cancelled":
        _give_back(s, b, c, "cancelled")
    elif free_places(s, c, b.id) < 1:
        _give_back(s, b, c, "full")
    else:
        b.status = "booked"
        _tell(s, "summer.booked", b, c)


def decide(s) -> None:
    """Once, after the day a week before the start: the course goes ahead or not."""
    scheduling.lock(s)
    due = select(SummerCourse).where(SummerCourse.status == "open", SummerCourse.first_day > clock.today())
    for c in list(s.scalars(due)):
        if clock.now() < _counting_ends(c) + DELIVERY:
            continue
        booked = list(s.scalars(select(SummerBooking).where(SummerBooking.course_id == c.id,
                                                            SummerBooking.status == "booked")))
        c.status = "going" if len(booked) >= MINIMUM else "cancelled"
        if c.status == "cancelled":
            for b in booked:
                _give_back(s, b, c, "cancelled")
