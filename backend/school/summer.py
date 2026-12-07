"""The July summer course: setting it up, booking a place and what the booking becomes."""

from datetime import date, timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import delete, or_, select, update
from sqlalchemy.orm import Session

from common import clock
from common.auth import Principal, require
from common.events import publish
from common.service import get_session
from common.web import fail, found, row
from school import families, joining, timetable
from school.models import (
    Application,
    Concert,
    Lesson,
    Place,
    Room,
    Student,
    SummerBooking,
    SummerCourse,
    Teacher,
)
from school.times import text

router = APIRouter()
office = require("director", "office")
director = require("director")
parent_only = require("parent")

START, MINUTES, DAYS = 9 * 60, 180, 5
PLACES, MIN_AGE, MAX_AGE = 12, 7, 12
HOLD = timedelta(minutes=15)
SET_UP_AHEAD = timedelta(days=8)
ENOUGH, CHECK_BEFORE = 6, timedelta(days=7)


def last_day(course: SummerCourse) -> date:
    return course.start + timedelta(days=DAYS - 1)


def age_on(born: date, day: date) -> int:
    return day.year - born.year - ((day.month, day.day) < (born.month, born.day))


# --- the hall ------------------------------------------------------------------------------


def held_room(
    session: Session, day: date, start: int, end: int, room_id: str, own: str = ""
) -> None:
    """Nothing else takes the course's room on its mornings."""
    query = select(SummerCourse).where(
        SummerCourse.room_id == room_id, SummerCourse.status == "open",
        SummerCourse.start <= day, SummerCourse.start >= day - timedelta(days=DAYS - 1),
    )
    for course in session.scalars(query):
        if course.id != own and start < START + MINUTES and START < end:
            raise fail("summer_course_then")


timetable.HELD_ROOMS.append(held_room)


class CourseIn(BaseModel):
    start: date


def place_course(session: Session, course: SummerCourse, body: CourseIn) -> None:
    if body.start.month != 7 or body.start.weekday() != 0:
        raise fail("not_a_july_monday")
    if body.start - clock.today() < SET_UP_AHEAD:
        raise fail("too_soon")
    # The hall is the room that holds the most people.
    room = session.scalar(select(Room).order_by(Room.capacity.desc(), Room.name).limit(1))
    if room is None:
        raise fail("room_too_small")
    if room.capacity < PLACES:
        raise fail("room_too_small")
    days = [body.start + timedelta(days=i) for i in range(DAYS)]
    end = START + MINUTES
    for day in days:
        held_room(session, day, START, end, room.id, own=course.id or "")
    lessons = select(Lesson).where(
        Lesson.date.in_(days), Lesson.room_id == room.id, Lesson.status == "planned")
    concerts = select(Concert).where(Concert.date.in_(days), Concert.room_id == room.id)
    busy: list[Lesson | Concert] = [*session.scalars(lessons), *session.scalars(concerts)]
    if any(x.start < end and START < x.start + x.minutes for x in busy):
        raise fail("room_busy")
    course.start, course.room_id = body.start, room.id


# --- places --------------------------------------------------------------------------------


def taking(session: Session, course_id: str) -> list[SummerBooking]:
    """Paid places, and the ones held while a parent pays."""
    query = select(SummerBooking).where(
        SummerBooking.course_id == course_id,
        or_(SummerBooking.status == "paid",
            (SummerBooking.status == "held") & (SummerBooking.held_until > clock.now())),
    )
    return list(session.scalars(query))


def locked(session: Session, course_id: str) -> SummerCourse:
    """Writing first makes bookings of one course wait for each other."""
    session.execute(
        update(SummerCourse).where(SummerCourse.id == course_id).values(price=SummerCourse.price))
    return found(session, SummerCourse, course_id)


def bookable(course: SummerCourse) -> bool:
    return course.status == "open" and bool(course.price) and clock.today() < course.start


def course_out(session: Session, course: SummerCourse) -> dict[str, Any]:
    taken = taking(session, course.id)
    return {
        "id": course.id, "start": str(course.start), "end": str(last_day(course)),
        "from": text(START), "to": text(START + MINUTES), "places": PLACES,
        "min_age": MIN_AGE, "max_age": MAX_AGE, "price": course.price,
        "status": course.status, "room": found(session, Room, course.room_id).name,
        "booked": sum(b.status == "paid" for b in taken),
        "places_left": max(PLACES - len(taken), 0),
    }


# --- the office and the director -----------------------------------------------------------


@router.get("/summer/courses", dependencies=[Depends(office)])
def courses(session: Session = Depends(get_session)) -> list[dict[str, Any]]:
    query = select(SummerCourse).order_by(SummerCourse.start.desc())
    return [course_out(session, c) for c in session.scalars(query)]


@router.post("/summer/courses", status_code=201, dependencies=[Depends(office)])
def add_course(body: CourseIn, session: Session = Depends(get_session)) -> dict[str, Any]:
    course = SummerCourse()
    place_course(session, course, body)
    session.add(course)
    session.commit()
    return course_out(session, course)


@router.put("/summer/courses/{course_id}", dependencies=[Depends(office)])
def change_course(
    course_id: str, body: CourseIn, session: Session = Depends(get_session)
) -> dict[str, Any]:
    course = locked(session, course_id)
    if session.scalar(
        select(SummerBooking.id).where(SummerBooking.course_id == course.id).limit(1)
    ):
        raise fail("has_bookings")
    place_course(session, course, body)
    session.commit()
    return course_out(session, course)


class PriceIn(BaseModel):
    price: int = Field(ge=1, le=1_000_000)  # whole CZK


@router.put("/summer/courses/{course_id}/price", dependencies=[Depends(director)])
def set_price(
    course_id: str, body: PriceIn, session: Session = Depends(get_session)
) -> dict[str, Any]:
    course = found(session, SummerCourse, course_id)
    course.price = body.price  # bookings already made keep their own amount
    session.commit()
    return course_out(session, course)


@router.get("/summer/courses/{course_id}/bookings", dependencies=[Depends(office)])
def course_bookings(
    course_id: str, session: Session = Depends(get_session)
) -> list[dict[str, Any]]:
    course = found(session, SummerCourse, course_id)
    query = select(SummerBooking).where(
        SummerBooking.course_id == course.id, SummerBooking.status.in_(["paid", "cancelled"])
    ).order_by(SummerBooking.last_name, SummerBooking.first_name)
    return [
        {"id": b.id, "child": f"{b.first_name} {b.last_name}",
         "age": age_on(b.birth_date, course.start), "parent_name": b.parent_name,
         "email": b.email, "phone": b.phone, "amount": b.amount, "status": b.status,
         "paid_on": str(b.paid_on)}
        for b in session.scalars(query)
    ]


# --- booking -------------------------------------------------------------------------------


@router.get("/public/summer")
def public_courses(session: Session = Depends(get_session)) -> list[dict[str, Any]]:
    query = select(SummerCourse).order_by(SummerCourse.start)
    keys = ("id", "start", "end", "from", "to", "min_age", "max_age", "price", "places_left")
    return [
        {k: out[k] for k in keys}
        for out in (course_out(session, c) for c in session.scalars(query) if bookable(c))
    ]


class BookingIn(BaseModel):
    parent_name: str = Field(min_length=1, max_length=200)
    email: str = Field(pattern=r"^\s*[^@\s]+@[^@\s]+\s*$", max_length=254)
    phone: str = Field(min_length=3, max_length=30)
    language: Literal["cs", "en"] = "cs"
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    birth_date: date
    privacy: bool = False


def same_child(a: SummerBooking, b: BookingIn) -> bool:
    return a.birth_date == b.birth_date and (
        a.first_name.casefold(), a.last_name.casefold()
    ) == (b.first_name.strip().casefold(), b.last_name.strip().casefold())


def held_out(booking: SummerBooking) -> dict[str, Any]:
    return {"booking_id": booking.id, "amount": booking.amount}


@router.post("/public/summer/{course_id}/book", status_code=201)
def book(
    course_id: str, body: BookingIn, session: Session = Depends(get_session)
) -> dict[str, Any]:
    """Holds a place for 15 minutes. It is the child's once billing says it is paid."""
    if not body.privacy:
        raise fail("privacy_not_acknowledged")
    email = body.email.strip().lower()
    if session.scalar(select(Teacher.id).where(Teacher.email == email)):
        raise fail("email_taken")
    course = locked(session, course_id)
    if not bookable(course):
        raise fail("course_closed")
    if not MIN_AGE <= age_on(body.birth_date, course.start) <= MAX_AGE:
        raise fail("wrong_age")
    taken = taking(session, course.id)
    for other in taken:
        if same_child(other, body):
            if other.status == "held" and other.email == email:
                return held_out(other)  # the same parent trying again
            raise fail("already_booked")
    if len(taken) >= PLACES:
        raise fail("course_full")
    assert course.price
    now = clock.now()
    booking = SummerBooking(
        course_id=course.id, parent_name=body.parent_name.strip(), email=email,
        phone=body.phone.strip(), language=body.language, first_name=body.first_name.strip(),
        last_name=body.last_name.strip(), birth_date=body.birth_date, amount=course.price,
        status="held", held_until=now + HOLD, created_at=now, privacy_ack_at=now,
    )
    session.add(booking)
    session.flush()
    publish(session, "summer.held", {
        "booking_id": booking.id, "course_id": course.id, "course_start": str(course.start),
        "amount": booking.amount, "parent_name": booking.parent_name, "email": email,
        "child_name": f"{booking.first_name} {booking.last_name}",
        "held_until": booking.held_until.isoformat(),
    })
    session.commit()
    return held_out(booking)


def tell(session: Session, booking: SummerBooking, course: SummerCourse, template: str) -> None:
    """One email to the parent who booked. It cannot be switched off."""
    family = session.get(families.Family, booking.family_id) if booking.family_id else None
    publish(session, "email.requested", {
        "to": booking.email, "language": family.language if family else booking.language,
        "template": template, "family_id": booking.family_id,
        "params": {
            "child": f"{booking.first_name} {booking.last_name}",
            "start_date": str(course.start), "end_date": str(last_day(course)),
            "from": text(START), "to": text(START + MINUTES), "amount": booking.amount,
        },
    })


def join(session: Session, booking: SummerBooking) -> None:
    """A paid booking joins the family with that address, or makes one."""
    if session.scalar(select(Teacher.id).where(Teacher.email == booking.email)):
        return
    family, student, new = joining.join_family(
        session, email=booking.email, parent_name=booking.parent_name, phone=booking.phone,
        language=booking.language,
        child=families.StudentIn(
            first_name=booking.first_name, last_name=booking.last_name,
            birth_date=booking.birth_date),
    )
    booking.family_id, booking.student_id, booking.made_family = family.id, student.id, new
    publish(session, "summer.joined", {"booking_id": booking.id, "family_id": family.id})


def paid(session: Session, p: dict[str, Any]) -> None:
    booking = session.get(SummerBooking, p["booking_id"])
    if booking is None:
        publish(session, "summer.refund", {"booking_id": p["booking_id"]})
        return
    if booking.status in ("paid", "cancelled"):
        return
    course = locked(session, booking.course_id)
    others = [b for b in taking(session, course.id) if b.id != booking.id]
    join(session, booking)
    booking.paid_on = date.fromisoformat(p["paid_on"])
    if course.status == "open" and len(others) < PLACES:
        booking.status = "paid"
        tell(session, booking, course, "summer_booked")
    else:
        full = course.status == "open"
        cancel(session, booking, course, "summer_no_place" if full else "summer_cancelled")


def cancel(
    session: Session, booking: SummerBooking, course: SummerCourse, template: str
) -> None:
    """The place is free, the money goes back and the parent is told."""
    booking.status = "cancelled"
    publish(session, "summer.refund", {"booking_id": booking.id})
    tell(session, booking, course, template)


def cancel_small_courses(session: Session) -> None:
    """Once for each course, after the day one week before it: six children, or none."""
    query = select(SummerCourse).where(
        SummerCourse.status == "open", SummerCourse.checked.is_(False),
        SummerCourse.start < clock.today() + CHECK_BEFORE,
    )
    for course_id in [c.id for c in session.scalars(query)]:
        course = locked(session, course_id)
        paid_ = [b for b in taking(session, course.id) if b.status == "paid"]
        last = course.start - CHECK_BEFORE
        if sum(b.paid_on is not None and b.paid_on <= last for b in paid_) >= ENOUGH:
            course.checked = True
            continue
        course.status = "cancelled"
        for booking in paid_:
            cancel(session, booking, course, "summer_cancelled")


@router.post("/summer/bookings/{booking_id}/cancel", dependencies=[Depends(office)])
def cancel_one(booking_id: str, session: Session = Depends(get_session)) -> dict[str, str]:
    booking = found(session, SummerBooking, booking_id)
    course = locked(session, booking.course_id)
    session.refresh(booking)
    if booking.status != "paid":
        raise fail("wrong_state")
    cancel(session, booking, course, "summer_booking_cancelled")
    session.commit()
    return {"status": booking.status}


def payment_failed(session: Session, p: dict[str, Any]) -> None:
    booking = session.get(SummerBooking, p["booking_id"])
    if booking and booking.status == "held":
        booking.status = "failed"


def forget_unpaid(session: Session) -> None:
    """Daily: the data of a booking nobody paid for goes after a day."""
    session.execute(delete(SummerBooking).where(
        SummerBooking.status.in_(["held", "failed"]),
        SummerBooking.created_at < clock.now() - timedelta(days=1),
    ))


# --- families ------------------------------------------------------------------------------


def only_summer(session: Session) -> set[str]:
    """Families the school knows only because they booked a summer course."""
    made = set(session.scalars(
        select(SummerBooking.family_id).where(SummerBooking.made_family.is_(True))))
    for model in (Application, Place):
        made -= set(session.scalars(
            select(Student.family_id).join(model, model.student_id == Student.id)))
    return {x for x in made if x}


def came_since(session: Session, day: date) -> set[str]:
    """Families with a summer course that ended after this day."""
    query = (
        select(SummerBooking.family_id)
        .join(SummerCourse, SummerCourse.id == SummerBooking.course_id)
        .where(SummerCourse.start > day - timedelta(days=DAYS - 1))
    )
    return {x for x in session.scalars(query) if x}


def of_family(session: Session, family_id: str) -> list[SummerBooking]:
    query = select(SummerBooking).where(SummerBooking.family_id == family_id)
    return list(session.scalars(query.order_by(SummerBooking.created_at)))


def download(session: Session, family_id: str) -> list[dict[str, Any]]:
    return [row(b) for b in of_family(session, family_id)]


@router.get("/my/summer")
def my_bookings(
    principal: Principal = Depends(parent_only), session: Session = Depends(get_session)
) -> list[dict[str, Any]]:
    result = []
    for booking in of_family(session, families.own_family(session, principal).id):
        if booking.status not in ("paid", "cancelled"):
            continue
        course = found(session, SummerCourse, booking.course_id)
        result.append({
            "id": booking.id, "child": f"{booking.first_name} {booking.last_name}",
            "start": str(course.start), "end": str(last_day(course)), "from": text(START),
            "to": text(START + MINUTES), "amount": booking.amount, "status": booking.status,
        })
    return result


HANDLERS = {"summer.paid": paid, "summer.failed": payment_failed}
