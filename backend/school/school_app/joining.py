"""From an application to a place: trial lesson, offer, waiting list, and going on next term."""
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from st_common import clock, events
from st_common.errors import AppError

from . import publish, timetable
from .calendar import is_free_day, lesson_dates
from .conflicts import Busy
from .models import (Application, Attendance, Child, Continuation, Enrolment, Family, FreeTime, GroupCourse,
                     Lesson, Offer, Room, Slot, Teacher, Term)
from .rules import age_on

OPEN = ("new", "trial", "waiting", "declined")


def link_family(db: Session, app: Application) -> Child:
    """Make (or find) the family and the child of an application, once the office acts on it."""
    if app.child_id:
        child = db.get(Child, app.child_id)
        if child.family.left_on:
            child.family.left_on = None
            publish.family(db, child.family)
        return child
    family = db.get(Family, app.family_id) if app.family_id else db.scalar(
        select(Family).where(Family.email == app.email))
    if not family:
        family = Family(email=app.email, parent_name=app.parent_name, phone=app.phone, language=app.language)
        db.add(family)
        db.flush()
        publish.family(db, family)
    elif family.left_on:
        family.left_on = None
        publish.family(db, family)
    child = db.scalar(select(Child).where(
        Child.family_id == family.id, func.lower(Child.first_name) == app.first_name.lower(),
        func.lower(Child.last_name) == app.last_name.lower(), Child.birth_date == app.birth_date))
    if not child:
        child = Child(family=family, first_name=app.first_name, last_name=app.last_name,
                      birth_date=app.birth_date)
        db.add(child)
        db.flush()
        publish.child(db, child)
    app.family_id, app.child_id = family.id, child.id
    return child


def _open(app: Application) -> None:
    if app.status not in OPEN:
        raise AppError("application_not_open", state=app.status)


def to_waiting_list(db: Session, app: Application) -> None:
    _open(app)
    link_family(db, app)
    app.status, app.closed_at = "waiting", None


def waiting_list(db: Session) -> list[Application]:
    """First come, first served."""
    return list(db.scalars(select(Application).where(Application.status == "waiting")
                           .order_by(Application.created_at, Application.id)))


def invite_to_individual_trial(db: Session, app: Application, day: date, start: int, teacher: Teacher,
                               room: Room, duration: int = 30) -> Lesson:
    timetable.lock(db)
    _open(app)
    if not app.instrument:
        raise AppError("choose_group_lesson")
    child = link_family(db, app)
    term = db.scalar(select(Term).where(Term.end_date >= day).order_by(Term.start_date).limit(1))
    if not term:
        raise AppError("outside_terms")
    if clock.at(day, start) <= clock.now():
        raise AppError("in_the_past")
    if is_free_day(day, publish.breaks_of(db, term.school_year)):
        raise AppError("free_day")
    timetable.ensure_open(db, day)
    timetable.check_teaches(teacher, app.instrument, None)
    timetable.check_room(room, app.instrument, None)
    timetable.check_opening_hours(room, day.weekday(), start, duration)
    timetable.check_availability(db, teacher, room, day.weekday(), start, duration)
    timetable.ensure_free(db, [Busy(day, start, start + duration, teacher.id, room.id, room.building_id,
                                    frozenset([child.id]))])
    item = Lesson(term_id=term.id, date=day, start_min=start, duration=duration, teacher_id=teacher.id,
                  room_id=room.id, teacher=teacher, room=room, kind="trial", instrument=app.instrument,
                  attendances=[Attendance(child_id=child.id, child=child)])
    db.add(item)
    publish.lesson(db, item)
    app.status = "trial"
    publish.notify(db, "school.trial.invited", child, item, date=day.isoformat())
    return item


def invite_to_group_trial(db: Session, app: Application, item: Lesson) -> None:
    """For a group course the child joins one lesson of the group."""
    timetable.lock(db)
    _open(app)
    if item.group_course_id != app.group_course_id or not app.group_course_id:
        raise AppError("wrong_group_lesson")
    if item.cancelled_by or clock.at(item.date, item.start_min) <= clock.now():
        raise AppError("in_the_past")
    child = link_family(db, app)
    if not any(a.child_id == child.id for a in item.attendances):
        timetable.ensure_free(db, [Busy(item.date, item.start_min, item.start_min + item.duration,
                                        children=frozenset([child.id]))], {("lesson", item.id)})
        item.attendances.append(Attendance(child_id=child.id, child=child))
        publish.lesson(db, item)
    app.status = "trial"
    publish.notify(db, "school.trial.invited", child, item, date=item.date.isoformat())


def group_taken(db: Session, slot: Slot, ignore_continuation: str | None = None) -> int:
    """Places of a group that are used or reserved."""
    db.flush()
    enrolled = db.scalar(select(func.count()).select_from(Enrolment).where(
        Enrolment.slot_id == slot.id, (Enrolment.end_date.is_(None)) | (Enrolment.end_date >= clock.today())))
    offered = db.scalar(select(func.count()).select_from(Offer).where(
        Offer.slot_id == slot.id, Offer.status == "pending"))
    kept = db.scalar(select(func.count()).select_from(Continuation).where(
        Continuation.slot_id == slot.id, Continuation.status == "pending",
        Continuation.id != (ignore_continuation or "")))
    return enrolled + offered + kept


def check_group_place(db: Session, slot: Slot, child: Child, first: date) -> None:
    course: GroupCourse = slot.group_course
    if group_taken(db, slot) >= course.capacity:
        raise AppError("group_full")
    age = age_on(child.birth_date, first)
    if not course.age_min <= age <= course.age_max:
        raise AppError("wrong_age", age=age, min=course.age_min, max=course.age_max)
    if db.scalar(select(Enrolment.id).join(Slot, Enrolment.slot_id == Slot.id).where(
            Enrolment.child_id == child.id, Enrolment.term_id == slot.term_id, Enrolment.end_date.is_(None),
            Slot.group_course_id == course.id).limit(1)):
        raise AppError("already_enrolled")
    dates = lesson_dates(slot.weekday, first, slot.term.end_date,
                         publish.breaks_of(db, slot.term.school_year))
    if not dates:
        raise AppError("no_lessons_left")
    timetable.ensure_free(db, [Busy(d, slot.start_min, slot.start_min + slot.duration,
                                    children=frozenset([child.id])) for d in dates],
                          {("slot", slot.id)}, concerts=False)


def check_paid(family: Family, term: Term) -> None:
    """No place for a term that has not started while an invoice is 30 days overdue."""
    if family.makeup_blocked and term.start_date > clock.today():
        raise AppError("unpaid_next_term")


def offer(db: Session, app: Application, term: Term, start_date: date, *, group_slot: Slot | None = None,
          teacher: Teacher | None = None, room: Room | None = None, weekday: int | None = None,
          start: int | None = None, duration: int | None = None) -> Offer:
    timetable.lock(db)
    _open(app)
    child = link_family(db, app)
    check_paid(child.family, term)
    first = max(start_date, term.start_date)
    if first > term.end_date:
        raise AppError("outside_terms")
    if app.group_course_id:
        if not group_slot or group_slot.group_course_id != app.group_course_id or group_slot.term_id != term.id:
            raise AppError("choose_group")
        check_group_place(db, group_slot, child, first)
        teacher, room = group_slot.teacher, group_slot.room
        weekday, start, duration = group_slot.weekday, group_slot.start_min, group_slot.duration
    else:
        if not (teacher and room) or weekday is None or start is None:
            raise AppError("incomplete_place", 422)
        duration = duration or app.duration
        timetable.check_weekly(db, term, teacher, room, weekday, start, duration, app.instrument, None,
                               [child.id], first)
    item = Offer(application_id=app.id, application=app, term_id=term.id, term=term,
                 slot_id=group_slot.id if group_slot else None, teacher_id=teacher.id, teacher=teacher,
                 room_id=room.id, room=room, weekday=weekday, start_min=start, duration=duration,
                 start_date=first)
    db.add(item)
    app.status, app.closed_at, app.duration = "offered", None, None if group_slot else duration
    db.flush()
    publish.notify(db, "school.offer.created", child, _OfferCourse(item), weekday=weekday,
                   start_date=first.isoformat())
    return item


class _OfferCourse:
    """An offer seen as something with a course, a teacher, a room and a time."""

    def __init__(self, item: Offer):
        app = item.application
        self.instrument, self.group_course = app.instrument, app.group_course
        self.teacher, self.room = item.teacher, item.room
        self.start_min, self.duration = item.start_min, item.duration


def answer_offer(db: Session, item: Offer, accept: bool) -> None:
    timetable.lock(db)
    if item.status != "pending":
        raise AppError("offer_closed")
    app = item.application
    if not accept:
        item.status, app.status, app.closed_at = "declined", "declined", clock.now()
        return
    child = db.get(Child, app.child_id)
    item.status = "accepted"
    db.flush()
    # Accepted after the start date: the student starts with the next lesson still ahead.
    now = clock.now()
    ahead = now.date() + timedelta(days=1 if now.hour * 60 + now.minute >= item.start_min else 0)
    first = max(item.start_date, ahead)
    if item.slot_id:
        slot = db.get(Slot, item.slot_id)
        check_group_place(db, slot, child, first)
    else:
        timetable.check_weekly(db, item.term, item.teacher, item.room, item.weekday, item.start_min,
                               item.duration, app.instrument, None, [child.id], first,
                               {("offer", item.id)}, availability=False)
        slot = Slot(term_id=item.term_id, term=item.term, teacher_id=item.teacher_id, teacher=item.teacher,
                    room_id=item.room_id, room=item.room, weekday=item.weekday, start_min=item.start_min,
                    duration=item.duration, instrument=app.instrument, start_date=first)
        db.add(slot)
        db.flush()
    enrol(db, child, slot, first)
    app.status, app.closed_at = "accepted", clock.now()


def withdraw_offer(db: Session, item: Offer) -> None:
    if item.status != "pending":
        raise AppError("offer_closed")
    item.status = "withdrawn"
    item.application.status = "waiting"


def enrol(db: Session, child: Child, slot: Slot, first: date) -> Enrolment:
    e = Enrolment(child_id=child.id, child=child, slot_id=slot.id, slot=slot, term_id=slot.term_id,
                  term=slot.term, start_date=first)
    db.add(e)
    db.flush()
    present = set()
    for item in timetable.slot_lessons(db, slot.id, first):
        present.add(item.date)
        if not item.marked_at and not any(a.child_id == child.id for a in item.attendances):
            item.attendances.append(Attendance(child_id=child.id, child=child, enrolment_id=e.id))
            publish.lesson(db, item)
    timetable.generate(db, slot, first)
    publish.enrolment(db, e)
    return e


def end_enrolment(db: Session, e: Enrolment, end_date: date) -> None:
    """The student stops. Lessons after `end_date` leave the timetable."""
    timetable.lock(db)
    e.end_date = end_date
    rows = db.scalars(select(Lesson).where(Lesson.slot_id == e.slot_id, Lesson.date > end_date)).all()
    if e.slot.instrument:
        e.slot.end_date = end_date
        timetable.remove_lessons(db, rows)
    else:
        for item in rows:
            mine = [a for a in item.attendances if a.child_id == e.child_id]
            if mine and not item.marked_at:
                item.attendances.remove(mine[0])
                publish.lesson(db, item)
    for cont in db.scalars(select(Continuation).where(
            Continuation.enrolment_id == e.id, Continuation.status == "pending")):
        cont.status = "declined"
    publish.enrolment(db, e)


def previous_term(db: Session, term: Term) -> Term | None:
    return db.scalar(select(Term).where(Term.end_date < term.start_date).order_by(Term.end_date.desc()).limit(1))


def open_continuations(db: Session, term: Term, deadline: date) -> int:
    """Ask every current student whether they go on, and keep their place until `deadline`."""
    timetable.lock(db)
    before = previous_term(db, term)
    if not before:
        raise AppError("no_previous_term")
    if not clock.today() <= deadline < term.start_date:
        raise AppError("bad_deadline")
    asked: dict[str, list[dict]] = {}
    slots: dict[tuple, Slot] = {}
    for e in db.scalars(select(Enrolment).where(Enrolment.term_id == before.id, Enrolment.end_date.is_(None))
                        .order_by(Enrolment.id)):
        if e.child.family.left_on or db.scalar(select(Continuation.id).where(
                Continuation.enrolment_id == e.id, Continuation.term_id == term.id)):
            continue
        old, group_slot = e.slot, None
        if old.group_course_id:
            key = (old.group_course_id, old.weekday, old.start_min, old.teacher_id)
            group_slot = slots.get(key) or db.scalar(select(Slot).where(
                Slot.term_id == term.id, Slot.group_course_id == old.group_course_id,
                Slot.weekday == old.weekday, Slot.start_min == old.start_min,
                Slot.teacher_id == old.teacher_id).limit(1))
            if not group_slot:
                group_slot = Slot(
                    term_id=term.id, term=term, teacher_id=old.teacher_id, teacher=old.teacher,
                    room_id=old.room_id, room=old.room, weekday=old.weekday, start_min=old.start_min,
                    duration=old.duration, group_course_id=old.group_course_id,
                    group_course=old.group_course, start_date=term.start_date)
                db.add(group_slot)
                db.flush()
                timetable.generate(db, group_slot)
            slots[key] = group_slot
        db.add(Continuation(enrolment_id=e.id, enrolment=e, term_id=term.id, term=term, deadline=deadline,
                            slot_id=group_slot.id if group_slot else None))
        db.flush()
        asked.setdefault(e.child.family_id, []).append(
            {"child_name": e.child.name, "course": publish.course_of(old)})
    for family_id, children in asked.items():
        events.publish(db, "school.continuation.opened", {
            "family_id": family_id, "children": children, "deadline": deadline.isoformat(),
            "unpaid": db.get(Family, family_id).makeup_blocked,
            "school_year": term.school_year, "term": term.number})
    return sum(len(c) for c in asked.values())


def answer_continuation(db: Session, cont: Continuation, goes_on: bool) -> None:
    timetable.lock(db)
    if cont.status != "pending":
        raise AppError("continuation_closed")
    if clock.today() > cont.deadline:
        raise AppError("deadline_passed")
    if not goes_on:
        cont.status = "declined"
        return
    old, child, term = cont.enrolment.slot, cont.enrolment.child, cont.term
    check_paid(child.family, term)  # the place stays kept until the deadline
    cont.status = "confirmed"
    db.flush()
    if cont.slot_id:
        slot = db.get(Slot, cont.slot_id)
    else:  # the same teacher and the same time
        timetable.check_weekly(db, term, old.teacher, old.room, old.weekday, old.start_min, old.duration,
                               old.instrument, None, [child.id], term.start_date,
                               {("continuation", cont.id)}, availability=False)
        slot = Slot(term_id=term.id, term=term, teacher_id=old.teacher_id, teacher=old.teacher,
                    room_id=old.room_id, room=old.room, weekday=old.weekday, start_min=old.start_min,
                    duration=old.duration, instrument=old.instrument, start_date=term.start_date)
        db.add(slot)
        db.flush()
    cont.new_enrolment_id = enrol(db, child, slot, term.start_date).id


def expire_continuations(db: Session, today: date) -> None:
    """After the date the place goes to the waiting list."""
    for cont in db.scalars(select(Continuation).where(
            Continuation.status == "pending", Continuation.deadline < today)):
        cont.status = "expired"


def reschedule(db: Session, slot: Slot, first: date, teacher: Teacher, room: Room, weekday: int,
               start: int) -> None:
    """Change the weekly time, teacher or room from `first` on."""
    timetable.lock(db)
    first = max(first, clock.today(), slot.start_date)
    children = [e.child_id for e in slot.enrolments if e.end_date is None]
    old = [x for x in timetable.slot_lessons(db, slot.id, first) if not x.marked_at and not x.cancelled_by]
    timetable.check_weekly(db, slot.term, teacher, room, weekday, start, slot.duration, slot.instrument,
                           slot.group_course, children, first,
                           {("slot", slot.id)})
    if slot.group_course_id and any(
            a.enrolment_id is None for x in old for a in x.attendances):
        raise AppError("trial_planned")
    timetable.remove_lessons(db, old)
    slot.teacher, slot.teacher_id, slot.room, slot.room_id = teacher, teacher.id, room, room.id
    slot.weekday, slot.start_min = weekday, start
    for item in db.scalars(select(Offer).where(Offer.slot_id == slot.id, Offer.status == "pending")):
        item.teacher, item.teacher_id, item.room, item.room_id = teacher, teacher.id, room, room.id
        item.weekday, item.start_min = weekday, start
    # Weeks that already have a lesson (cancelled or marked) keep it.
    kept = {x.date.isocalendar()[:2] for x in timetable.slot_lessons(db, slot.id, first)}
    timetable.generate(db, slot, first)
    for item in timetable.slot_lessons(db, slot.id, first):
        if item.date.weekday() == weekday and item.date.isocalendar()[:2] in kept and not item.marked_at \
                and not item.cancelled_by:
            timetable.remove_lessons(db, [item])
    for e in slot.enrolments:
        publish.enrolment(db, e)


def leave_future(db: Session, family: Family) -> None:
    """Take a leaving family out of everything that is still ahead."""
    today = clock.today()
    for app in db.scalars(select(Application).where(Application.family_id == family.id)):
        for item in db.scalars(select(Offer).where(Offer.application_id == app.id, Offer.status == "pending")):
            item.status = "withdrawn"
        if app.status in ("new", "trial", "waiting", "offered"):
            app.status, app.closed_at = "closed", clock.now()
    ids = [c.id for c in family.children]
    for e in db.scalars(select(Enrolment).where(
            Enrolment.child_id.in_(ids), (Enrolment.end_date.is_(None)) | (Enrolment.end_date > today))):
        end_enrolment(db, e, today)
    for item in db.scalars(select(Lesson).join(Attendance, Attendance.lesson_id == Lesson.id).where(
            Attendance.child_id.in_(ids), Lesson.date > today, Lesson.kind.in_(["makeup", "trial"]))).unique():
        if item.kind == "makeup" or not item.group_course_id:
            for free in db.scalars(select(FreeTime).where(FreeTime.lesson_id == item.id)):
                free.lesson_id = None
            publish.lesson(db, item, deleted=True)
            db.delete(item)
        else:
            for a in [a for a in item.attendances if a.child_id in ids]:
                item.attendances.remove(a)
            publish.lesson(db, item)
