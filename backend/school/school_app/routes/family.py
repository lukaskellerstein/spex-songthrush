"""The parents' portal. A parent sees and changes only their own family."""
from datetime import timedelta

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from st_common import clock
from st_common.auth import User, parent_only
from st_common.clock import hhmm
from st_common.errors import forbidden, not_found

from .. import families, joining, lessons, publish, timetable
from ..models import (Application, Attendance, Child, Concert, ConcertItem, Continuation, Enrolment, Family,
                      Lesson, Offer)
from .common import DB, lesson_view, slot_view, term_view
from .public import NewApplication, create_application

router = APIRouter()
Parent = Depends(parent_only)


def my_family(db: Session, user: User) -> Family:
    family = db.get(Family, user.family_id)
    if not family:
        raise not_found("family")
    return family


def my_child(family: Family, child_id: str) -> Child:
    child = next((c for c in family.children if c.id == child_id), None)
    if not child:
        raise forbidden()
    return child


class Profile(BaseModel):
    phone: str = Field(max_length=50)
    language: str = Field(pattern="^(cs|en)$")
    address: str = Field("", max_length=300)


class Consent(BaseModel):
    photo_consent: bool


class Excuse(BaseModel):
    child_id: str


class Booking(BaseModel):
    child_id: str
    lesson_id: str
    free_time_id: str


@router.get("/family")
def portal(user: User = Parent, db: Session = DB) -> dict:
    family = my_family(db, user)
    ids = [c.id for c in family.children]
    today = clock.today()
    enrolments = db.scalars(select(Enrolment).where(Enrolment.child_id.in_(ids))).all()
    current = [e for e in enrolments if e.term.end_date >= today and (e.end_date is None or e.end_date >= today)]
    mine = db.scalars(
        select(Lesson).join(Attendance, Attendance.lesson_id == Lesson.id)
        .where(Attendance.child_id.in_(ids), Lesson.date >= today - timedelta(days=200))
        .order_by(Lesson.date, Lesson.start_min)).unique().all()
    applications = db.scalars(select(Application).where(Application.family_id == family.id)
                              .order_by(Application.created_at)).all()
    offers = db.scalars(select(Offer).where(
        Offer.application_id.in_([a.id for a in applications]), Offer.status == "pending")).all()
    continuations = db.scalars(select(Continuation).where(
        Continuation.enrolment_id.in_([e.id for e in enrolments]), Continuation.status == "pending")).all()
    concerts = db.scalars(select(Concert).join(ConcertItem, ConcertItem.concert_id == Concert.id)
                          .where(ConcertItem.child_id.in_(ids), Concert.booked, Concert.date >= today)
                          .order_by(Concert.date)).unique().all()
    names = {c.id: c.name for c in family.children}
    return {
        "family": {"id": family.id, "name": family.parent_name, "email": family.email, "phone": family.phone,
                   "language": family.language, "address": family.address,
                   "makeup_blocked": family.makeup_blocked},
        "children": [{"id": c.id, "name": c.name, "birth_date": c.birth_date.isoformat(),
                      "photo_consent": c.photo_consent} for c in family.children],
        "enrolments": [slot_view(e.slot) | {
            "id": e.id, "slot_id": e.slot_id, "child_id": e.child_id, "term": term_view(e.term),
            "from": e.start_date.isoformat()} for e in current],
        "lessons": [lesson_view(x, set(ids)) for x in mine],
        "applications": [{"id": a.id, "child": f"{a.first_name} {a.last_name}", "status": a.status,
                          "course": publish.course_of(a)} for a in applications],
        "offers": [{"id": o.id, "child": f"{o.application.first_name} {o.application.last_name}",
                    "course": publish.course_of(joining._OfferCourse(o)), "teacher_name": o.teacher.name,
                    "weekday": o.weekday, "start": hhmm(o.start_min), **publish.place_of(o.room),
                    "start_date": o.start_date.isoformat()} for o in offers],
        "continuations": [{"id": c.id, "child": names[c.enrolment.child_id], "deadline": c.deadline.isoformat(),
                           "term": term_view(c.term), "course": publish.course_of(c.enrolment.slot),
                           "teacher_name": c.enrolment.slot.teacher.name, "weekday": c.enrolment.slot.weekday,
                           "start": hhmm(c.enrolment.slot.start_min),
                           "open": c.deadline >= today} for c in continuations],
        "makeup_rights": [{"lesson_id": x.id, "child_id": child_id, "child": names[child_id], "reason": why,
                           "date": x.date.isoformat(), "course": publish.course_of(x),
                           "teacher_name": x.teacher.name}
                          for x, child_id, why in lessons.rights(db, ids)],
        "concerts": [{"title": c.title, "date": c.date.isoformat(), "start": hhmm(c.start_min),
                      **publish.place_of(c.room),
                      "pieces": [{"child": i.child.name, "piece": i.piece, "teacher": i.teacher.name}
                                 for i in c.items if i.child_id in ids]} for c in concerts],
    }


@router.patch("/family")
def update_profile(body: Profile, user: User = Parent, db: Session = DB) -> dict:
    family = my_family(db, user)
    family.phone, family.language, family.address = body.phone, body.language, body.address
    publish.family(db, family)
    return {}


@router.patch("/family/children/{child_id}")
def consent(child_id: str, body: Consent, user: User = Parent, db: Session = DB) -> dict:
    my_child(my_family(db, user), child_id).photo_consent = body.photo_consent
    return {}


@router.post("/family/applications")
def apply(body: NewApplication, user: User = Parent, db: Session = DB) -> dict:
    app = create_application(db, body, my_family(db, user))
    return {"id": app.id}


@router.post("/family/offers/{offer_id}/{answer}")
def answer_offer(offer_id: str, answer: str, user: User = Parent, db: Session = DB) -> dict:
    offer = db.get(Offer, offer_id)
    if not offer or offer.application.family_id != user.family_id or answer not in ("accept", "decline"):
        raise not_found("offer")
    joining.answer_offer(db, offer, answer == "accept")
    return {}


@router.post("/family/continuations/{continuation_id}/{answer}")
def answer_continuation(continuation_id: str, answer: str, user: User = Parent, db: Session = DB) -> dict:
    cont = db.get(Continuation, continuation_id)
    if not cont or cont.enrolment.child.family_id != user.family_id or answer not in ("confirm", "decline"):
        raise not_found("continuation")
    joining.answer_continuation(db, cont, answer == "confirm")
    return {}


@router.post("/family/lessons/{lesson_id}/excuse")
def excuse(lesson_id: str, body: Excuse, user: User = Parent, db: Session = DB) -> dict:
    child = my_child(my_family(db, user), body.child_id)
    timetable.lock(db)
    return {"in_time": lessons.excuse(db, timetable.get(db, Lesson, lesson_id), child.id)}


@router.get("/family/makeup-times")
def makeup_times(lesson_id: str, child_id: str, user: User = Parent, db: Session = DB) -> list:
    child = my_child(my_family(db, user), child_id)
    original = timetable.get(db, Lesson, lesson_id)
    if (original.id, child.id) not in {(x.id, c) for x, c, _ in lessons.rights(db, [child.id])}:
        return []
    return [{"id": f.id, "date": f.date.isoformat(), "start": hhmm(f.start_min), "duration": f.duration,
             "teacher_name": f.teacher.name, **publish.place_of(f.room)}
            for f in lessons.free_times_for(db, original)]


@router.post("/family/makeups")
def book(body: Booking, user: User = Parent, db: Session = DB) -> dict:
    child = my_child(my_family(db, user), body.child_id)
    item = lessons.book(db, child, timetable.get(db, Lesson, body.lesson_id), body.free_time_id)
    return {"id": item.id}


@router.get("/export/me")
def export_me(user: User = Parent, db: Session = DB) -> dict:
    return families.export(db, my_family(db, user))
