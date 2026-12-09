from datetime import date

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .models import (CardSession, Child, Enrolment, Family, LessonRecord, RefundPaid, Rental, SummerBooking,
                     SummerCourse, Teacher, Term)


def _day(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


def _upsert(db: Session, model, id: str, **values):
    item = db.get(model, id)
    if not item:
        item = model(id=id)
        db.add(item)
    for key, value in values.items():
        setattr(item, key, value)
    return item


def term(db, d, _):
    _upsert(db, Term, d["id"], school_year=d["school_year"], number=d["number"], start_date=_day(d["start"]),
            end_date=_day(d["end"]))


def family(db, d, _):
    _upsert(db, Family, d["family_id"], name=d["name"], email=d["email"], language=d["language"],
            address=d["address"], left_on=_day(d["left_on"]))


def family_deleted(db: Session, d: dict, _) -> None:
    """Delete the family's personal data. Invoices stay: the law says ten years."""
    family_id = d["family_id"]
    db.execute(delete(CardSession).where(CardSession.family_id == family_id))
    db.execute(delete(Enrolment).where(Enrolment.family_id == family_id))
    db.execute(delete(Child).where(Child.family_id == family_id))
    db.execute(delete(RefundPaid).where(RefundPaid.family_id == family_id))
    # An instrument that never came back stays recorded: it belongs to the school.
    db.execute(delete(Rental).where(Rental.family_id == family_id, Rental.returned_on.is_not(None)))
    for lesson in db.scalars(select(LessonRecord)):
        if any(m["family_id"] == family_id for m in lesson.marks):
            lesson.marks = [m for m in lesson.marks if m["family_id"] != family_id]
    # Summer course payments stay as money records, without the child's name.
    db.execute(delete(SummerBooking).where(
        SummerBooking.family_id == family_id, SummerBooking.status.in_(["paying", "declined"])))
    for booking in db.scalars(select(SummerBooking).where(SummerBooking.family_id == family_id)):
        booking.child_name = ""
    db.execute(delete(Family).where(Family.id == family_id))


def child(db, d, _):
    born = {"birth_date": _day(d["birth_date"])} if "birth_date" in d else {}  # older events have none
    _upsert(db, Child, d["child_id"], family_id=d["family_id"], name=d["name"], **born)


def teacher(db, d, _):
    _upsert(db, Teacher, d["id"], name=d["name"], active=d["active"])


def enrolment(db, d, _):
    _upsert(db, Enrolment, d["enrolment_id"], family_id=d["family_id"], child_id=d["child_id"],
            child_name=d["child_name"], term_id=d["term_id"], price_code=d["price_code"], course=d["course"],
            lessons_total=d["lessons_total"], lessons_billable=d["lessons_billable"],
            start_date=_day(d["start_date"]), end_date=_day(d["end_date"]))


def lesson(db, d, _):
    known = db.get(LessonRecord, d["lesson_id"])
    if known and known.version >= d["version"]:
        return
    _upsert(db, LessonRecord, d["lesson_id"], version=d["version"], deleted=d["deleted"], term_id=d["term_id"],
            date=_day(d["date"]), duration=d["duration"], teacher_id=d["teacher_id"], kind=d["kind"],
            course=d["course"], cancelled=d["cancelled"], marked=d["marked"],
            original_lesson_id=d["original_lesson_id"], marks=d["marks"])


def summer_course(db, d, _):
    _upsert(db, SummerCourse, d["id"], start_date=_day(d["start"]), end_date=_day(d["end"]),
            start_time=d["start_time"], end_time=d["end_time"], room=d["room"], building=d["building"])


HANDLERS = {
    "school.summer_course.upserted": summer_course,
    "school.term.upserted": term,
    "school.family.upserted": family,
    "school.family.deleted": family_deleted,
    "school.child.upserted": child,
    "school.teacher.upserted": teacher,
    "school.enrolment.upserted": enrolment,
    "school.lesson.upserted": lesson,
}
