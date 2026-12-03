"""A family's data: download, leaving, and deleting a year later."""
from datetime import date

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from st_common import clock, events
from st_common.clock import add_years, hhmm

from . import joining, publish
from .models import (Application, Attendance, Child, ConcertItem, Continuation, Enrolment, Family, Lesson,
                     Offer)


def leave(db: Session, family: Family) -> None:
    if family.left_on:
        return
    joining.leave_future(db, family)
    family.left_on = clock.today()
    publish.family(db, family)


def delete_family(db: Session, family: Family) -> None:
    """Delete every personal data of the family here and tell the other services."""
    ids = list(db.scalars(select(Child.id).where(Child.family_id == family.id)))
    db.execute(delete(Attendance).where(Attendance.child_id.in_(ids)))
    db.execute(delete(ConcertItem).where(ConcertItem.child_id.in_(ids)))
    db.execute(delete(Application).where(
        (Application.family_id == family.id) | (Application.email == family.email)))
    db.execute(delete(Enrolment).where(Enrolment.child_id.in_(ids)))
    db.execute(delete(Child).where(Child.family_id == family.id))
    events.publish(db, "school.family.deleted", {"family_id": family.id})
    db.execute(delete(Family).where(Family.id == family.id))
    db.expire_all()


def purge(db: Session, today: date) -> None:
    """One year after a family left (or after an application that led nowhere), delete its data."""
    limit = add_years(today, -1)
    for family in db.scalars(select(Family).where(Family.left_on.is_not(None), Family.left_on <= limit)).all():
        delete_family(db, family)
    # Applicants who never became students.
    old = db.scalars(select(Application).where(
        Application.status.in_(["declined", "closed"]), Application.closed_at.is_not(None))).all()
    for app in [a for a in old if a.closed_at.date() <= limit]:
        family_id = app.family_id
        db.delete(app)
        db.flush()
        if family_id and not db.scalar(select(Application.id).where(Application.family_id == family_id).limit(1)) \
                and not db.scalar(select(Enrolment.id).join(Child, Enrolment.child_id == Child.id)
                                  .where(Child.family_id == family_id).limit(1)):
            delete_family(db, db.get(Family, family_id))


def export(db: Session, family: Family) -> dict:
    ids = [c.id for c in family.children]
    names = {c.id: c.name for c in family.children}
    applications = db.scalars(select(Application).where(
        (Application.family_id == family.id) | (Application.email == family.email))).all()
    offers = db.scalars(select(Offer).where(Offer.application_id.in_([a.id for a in applications])))
    enrolments = db.scalars(select(Enrolment).where(Enrolment.child_id.in_(ids))).all()
    attendance = db.execute(
        select(Attendance, Lesson).join(Lesson, Attendance.lesson_id == Lesson.id)
        .where(Attendance.child_id.in_(ids)).order_by(Lesson.date)).unique().all()
    answers = db.scalars(select(Continuation).where(Continuation.enrolment_id.in_([e.id for e in enrolments])))
    pieces = db.scalars(select(ConcertItem).where(ConcertItem.child_id.in_(ids)))

    def iso(value):
        return value.isoformat() if value else None

    return {
        "family": {"name": family.parent_name, "email": family.email, "phone": family.phone,
                   "language": family.language, "address": family.address, "left_on": iso(family.left_on),
                   "makeup_booking_blocked": family.makeup_blocked},
        "children": [{"name": c.name, "birth_date": iso(c.birth_date), "photo_consent": c.photo_consent}
                     for c in family.children],
        "applications": [
            {"child": f"{a.first_name} {a.last_name}", "birth_date": iso(a.birth_date), "status": a.status,
             "parent": a.parent_name, "email": a.email, "phone": a.phone, "instrument": a.instrument,
             "group": a.group_course.name_en if a.group_course else None,
             "preferred_times": a.preferred_times, "experience": a.experience, "sent": iso(a.created_at)}
            for a in applications],
        "offers": [{"teacher": o.teacher.name, "weekday": o.weekday, "time": hhmm(o.start_min),
                    "term": f"{o.term.school_year}/{o.term.number}", "status": o.status} for o in offers],
        "enrolments": [
            {"child": names[e.child_id], "term": f"{e.term.school_year}/{e.term.number}",
             "course": publish.course_of(e.slot), "teacher": e.slot.teacher.name, "weekday": e.slot.weekday,
             "time": hhmm(e.slot.start_min), "from": iso(e.start_date), "to": iso(e.end_date)}
            for e in enrolments],
        "continuations": [{"child": names[c.enrolment.child_id], "status": c.status,
                           "deadline": iso(c.deadline)} for c in answers],
        "lessons": [
            {"child": names[a.child_id], "date": iso(x.date), "time": hhmm(x.start_min), "kind": x.kind,
             "course": publish.course_of(x), "teacher": x.teacher.name, "cancelled_by": x.cancelled_by,
             "mark": a.mark, "note": a.note, "excused_at": iso(a.excused_at)}
            for a, x in attendance],
        "concert_pieces": [{"child": names[p.child_id], "piece": p.piece, "teacher": p.teacher.name}
                           for p in pieces],
    }
