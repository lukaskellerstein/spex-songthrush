from sqlalchemy.dialects.postgresql import insert

from .models import ClosedMonth, Family, Teacher


def account_saved(s, p):
    if p["role"] != "teacher":
        return
    t = s.get(Teacher, p["id"])
    if t is None:
        t = Teacher(id=p["id"])
        s.add(t)
    t.name, t.email, t.active = p["name"], p["email"], p["active"]


def block_changed(s, p):
    if f := s.get(Family, p["family_id"]):
        f.blocked = p["blocked"]


def month_closed(s, p):
    s.execute(insert(ClosedMonth).values(year=p["year"], month=p["month"]).on_conflict_do_nothing())


HANDLERS = {"account.saved": account_saved, "family.block_changed": block_changed, "month.closed": month_closed}
