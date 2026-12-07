from typing import Any

from sqlalchemy.orm import Session

from common.events import Handler
from school import summer
from school.attendance import month_closed
from school.models import Family, Teacher


def family_blocked(session: Session, p: dict[str, Any]) -> None:
    """Billing says an invoice is thirty days overdue, or no longer."""
    family = session.get(Family, p["id"])
    if family:
        family.blocked = p["blocked"]


def account_changed(session: Session, p: dict[str, Any]) -> None:
    if p["role"] != "teacher":
        return
    teacher = session.get(Teacher, p["id"]) or Teacher(id=p["id"])
    teacher.name, teacher.email, teacher.active = p["name"], p["email"], p["active"]
    session.add(teacher)


HANDLERS: dict[str, Handler] = {
    "account.created": account_changed,
    "account.changed": account_changed,
    "month.closed": month_closed,
    "family.blocked": family_blocked,
    **summer.HANDLERS,
}
