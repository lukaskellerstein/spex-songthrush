from sqlalchemy.orm import Session

from . import publish
from .models import ClosedMonth, Family, SummerCourse, Teacher


def account_upserted(db: Session, data: dict, event_id: str) -> None:
    """The office makes teacher accounts in identity; the teacher appears here."""
    if data["role"] != "teacher":
        return
    teacher = db.get(Teacher, data["id"])
    if not teacher:
        teacher = Teacher(id=data["id"], teaches=[])
        db.add(teacher)
    teacher.name, teacher.email, teacher.active = data["name"], data["email"], data["active"]
    db.flush()
    publish.teacher(db, teacher)


def family_blocked(db: Session, data: dict, event_id: str) -> None:
    family = db.get(Family, data["family_id"])
    if family:
        family.makeup_blocked = data["blocked"]


def month_closed(db: Session, data: dict, event_id: str) -> None:
    if not db.get(ClosedMonth, data["month"]):
        db.add(ClosedMonth(month=data["month"]))


def summer_course_cancelled(db: Session, data: dict, event_id: str) -> None:
    course = db.get(SummerCourse, data["id"])
    if course:
        course.cancelled = True  # the hall is free again


HANDLERS = {
    "billing.summer_course.cancelled": summer_course_cancelled,
    "identity.account.upserted": account_upserted,
    "billing.family.blocked": family_blocked,
    "billing.month.closed": month_closed,
}
