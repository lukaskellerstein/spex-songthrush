from datetime import date

from sqlalchemy import delete, select

from . import gateways, service
from .models import Contact, Enrolment, Message, Preference, Term


def _upsert(s, model, id_name: str, id_value: str, values: dict):
    obj = s.get(model, id_value)
    if obj is None:
        obj = model(**{id_name: id_value})
        s.add(obj)
    for k, v in values.items():
        setattr(obj, k, v)
    s.flush()


def family_saved(s, p):
    _upsert(s, Contact, "family_id", p["id"], {k: p[k] for k in ("name", "email", "phone", "language")})


def family_erased(s, p):
    for m in s.scalars(select(Message).where(Message.family_id == p["id"])):
        gateways.remove(m.id)
        s.delete(m)
    for model in (Contact, Preference, Enrolment):
        s.execute(delete(model).where(model.family_id == p["id"]))


def enrolment_saved(s, p):
    _upsert(s, Enrolment, "id", p["id"],
            {k: p[k] for k in ("family_id", "teacher_id", "course_id", "term_id", "status")})


def year_saved(s, p):
    for t in p["terms"]:
        _upsert(s, Term, "id", t["id"], {"ends": date.fromisoformat(t["ends"])})


def signin(s, p):
    service.notify(s, "signin", p["family_id"], {"link": p["link"]}, to=p["email"], language=p["language"])


def cancelled(s, p):
    service.notify(s, "lesson_cancelled", p["family_id"], p)
    if p["same_day"]:
        service.text(s, p["family_id"], p)


def _simple(category):
    return lambda s, p: service.notify(s, category, p["family_id"], p)


def _invoice(category):
    # Sent to the address on the invoice, whatever the choices say.
    return lambda s, p: service.notify(s, category, p["family_id"], p, to=p["email"], language=p["language"])


def summer_returned(s, p):
    if p["family_id"]:
        service.notify(s, f"summer_{p['reason']}", p["family_id"], p)


HANDLERS = {
    "family.saved": family_saved, "family.erased": family_erased, "enrolment.saved": enrolment_saved,
    "year.saved": year_saved, "signin.link_requested": signin, "lesson.cancelled": cancelled,
    "place.offered": _simple("place_offered"),
    "reenrolment.asked": _simple("reenrolment"), "reenrolment.held": _simple("held"),
    "place.lapsed": _simple("lapsed"), "makeup.booked": _simple("makeup_booked"),
    "invoice.sent": _invoice("invoice"), "invoice.reminder": _invoice("reminder"),
    "summer.booked": _simple("summer_booked"), "summer.refund": summer_returned,
}
