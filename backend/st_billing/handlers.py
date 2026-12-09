"""Keep billing's copies of what the school says."""
from datetime import date

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert

from . import payroll, summer
from .models import ClosedMonth, Enrolment, Family, LessonFact, Refund, Rental, Term


def _upsert(s, model, key: dict, values: dict):
    obj = s.get(model, tuple(key.values()) if len(key) > 1 else next(iter(key.values())))
    if obj is None:
        obj = model(**key)
        s.add(obj)
    for k, v in values.items():
        setattr(obj, k, v)
    s.flush()


def family_saved(s, p):
    _upsert(s, Family, {"id": p["id"]}, {k: p[k] for k in ("name", "email", "language")})


def family_erased(s, p):
    """Invoices stay (the law); the working copies go."""
    summer.erase(s, p["id"])
    s.execute(delete(Family).where(Family.id == p["id"]))
    s.execute(delete(Enrolment).where(Enrolment.family_id == p["id"]))
    s.execute(delete(Refund).where(Refund.family_id == p["id"], Refund.invoice_id.is_(None)))
    for rental in s.scalars(select(Rental).where(Rental.family_id == p["id"], Rental.returned_on.is_not(None))):
        rental.student_name = "—"


def year_saved(s, p):
    for t in p["terms"]:
        _upsert(s, Term, {"id": t["id"]}, {
            "year_id": p["id"], "year_name": p["name"], "number": t["number"],
            "starts": date.fromisoformat(t["starts"]), "ends": date.fromisoformat(t["ends"])})


def enrolment_saved(s, p):
    _upsert(s, Enrolment, {"id": p["id"]}, {k: p[k] for k in (
        "family_id", "student_id", "student_name", "term_id", "year_id", "course_name_cs", "course_name_en",
        "price_code", "total_lessons", "billable_lessons", "status")})


def lesson_saved(s, p):
    day = date.fromisoformat(p["date"])
    old = s.get(LessonFact, p["id"])
    for d in {day, old.date if old else day}:
        if s.get(ClosedMonth, (d.year, d.month)):
            return  # a closed month never changes
    if p["state"] == "removed":
        if old:
            s.delete(old)
        return
    _upsert(s, LessonFact, {"id": p["id"]}, {
        "teacher_id": p["teacher_id"], "teacher_name": p["teacher_name"], "date": day, "minutes": p["minutes"],
        "kind": p["kind"], "state": p["state"]})


def refund_due(s, p):
    s.execute(insert(Refund).values(lesson_id=p["lesson_id"], enrolment_id=p["enrolment_id"],
                                    family_id=p["family_id"], date=date.fromisoformat(p["date"]))
              .on_conflict_do_nothing())


HANDLERS = {"family.saved": family_saved, "family.erased": family_erased, "year.saved": year_saved,
            "enrolment.saved": enrolment_saved, "lesson.saved": lesson_saved, "refund.due": refund_due,
            "summer.checkout": summer.asked, "summer.refund": summer.refund}
