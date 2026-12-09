"""Applying, trial lessons, offers, the waiting list, weekly slots and re-enrolment."""
from datetime import date, datetime, time, timedelta

from sqlalchemy import delete, func, or_, select

from st_common import clock
from st_common.errors import ApiError, not_found
from st_common.events import emit

from . import calendar, lessons, people, scheduling
from .models import (Application, Course, Enrolment, Family, Lesson, Participant, Slot, Student, Teacher, Term)
from .setup import LENGTHS

HOLDING = ("offered", "awaiting", "active")  # statuses that occupy a place
OPEN = ("new", "trial", "waiting", "offered")


def child_of(s, *, family_id, by_family, parent_name, email, phone, language, child_name,
             birth_date) -> tuple[Family, Student]:
    """The family and the child of a form, made if we do not know them yet."""
    if family_id:
        family = s.get(Family, family_id)
        if family is None:
            raise not_found()
        if by_family:
            family.left_on = None
    else:
        # An address we know joins its family; the stored contact is not overwritten.
        family = s.scalar(select(Family).where(Family.email == email.strip().lower()))
        if family is None:
            family = people.create_family(s, parent_name, email, phone, language)
    name = child_name.strip()
    student = s.scalar(select(Student).where(Student.family_id == family.id, Student.birth_date == birth_date,
                                             func.lower(Student.name) == name.lower()))
    if student is None:
        student = Student(family_id=family.id, name=name, birth_date=birth_date)
        s.add(student)
        s.flush()
    return family, student


def apply(s, *, parent_name, email, phone, language, child_name, birth_date, course_id, duration, preferred,
          experience, family_id: str | None = None,
          by_family: bool = False) -> Application:
    course = s.get(Course, course_id)
    if course is None or not course.active:
        raise ApiError("invalid", fields="course")
    if course.kind == "individual" and duration not in LENGTHS:
        raise ApiError("invalid", fields="duration")
    if not date(1900, 1, 1) <= birth_date <= clock.today():
        raise ApiError("invalid", fields="birth_date")
    family, student = child_of(s, family_id=family_id, by_family=by_family, parent_name=parent_name, email=email,
                               phone=phone, language=language, child_name=child_name, birth_date=birth_date)
    waiting = s.scalar(select(func.count()).select_from(Application).join(Student)
                       .where(Student.family_id == family.id, Application.status.in_(OPEN)))
    if waiting >= 10:
        raise ApiError("too_many_applications", 429)
    app = Application(student_id=student.id, course_id=course.id,
                      duration=duration if course.kind == "individual" else None,
                      preferred=preferred.strip(), experience=experience.strip(), created_at=clock.now())
    s.add(app)
    s.flush()
    return app


def get_application(s, application_id: str, *allowed: str) -> Application:
    app = s.get(Application, application_id, with_for_update=True)
    if app is None:
        raise not_found()
    if app.status not in allowed:
        raise ApiError("wrong_status")
    return app


def _came_back(s, student_id: str) -> None:
    """The office is working with the family again: it is no longer leaving."""
    s.get(Family, s.get(Student, student_id).family_id).left_on = None


def wait(s, application_id: str) -> None:
    app = get_application(s, application_id, "new", "trial", "declined")
    app.status = "waiting"
    _came_back(s, app.student_id)


def withdraw(s, application_id: str) -> None:
    get_application(s, application_id, "new", "trial", "waiting", "declined").status = "withdrawn"


def waiting_list(s, course_id: str) -> list[Application]:
    """First come, first served: by the day they applied."""
    s.flush()
    return list(s.scalars(select(Application).where(Application.course_id == course_id,
                                                   Application.status == "waiting")
                          .order_by(Application.created_at)))


def trial(s, application_id: str, teacher_id: str, room_id: str, day: date, start: time) -> Lesson:
    scheduling.lock(s)
    app = get_application(s, application_id, "new", "waiting", "trial", "declined")
    course = s.get(Course, app.course_id)
    duration = course.duration or app.duration
    term = s.scalar(select(Term).where(Term.starts <= day, Term.ends >= day))
    if term is None:
        raise ApiError("outside_term")
    if calendar.is_day_off(s, term, day):
        raise ApiError("day_off")
    if datetime.combine(day, start) <= clock.now():
        raise ApiError("in_past")
    scheduling.get_teacher(s, teacher_id)
    room = scheduling.get_room(s, room_id)
    scheduling.check_room(s, room, course)
    scheduling.check_open(s, room, day.weekday(), start, duration)
    scheduling.check_available(s, teacher_id, room, day.weekday(), start, duration)
    scheduling.check_clashes(s, day, start, duration, room_id, teacher_id, [app.student_id])
    lesson = Lesson(term_id=term.id, course_id=course.id, kind="trial", date=day, start=start, duration=duration,
                    room_id=room_id, teacher_id=teacher_id)
    s.add(lesson)
    s.flush()
    s.add(Participant(lesson_id=lesson.id, student_id=app.student_id))
    app.status = "trial"
    _came_back(s, app.student_id)
    lessons.publish(s, lesson)
    return lesson


def create_slot(s, course: Course, term: Term, teacher_id: str, room_id: str, weekday: int, start: time,
                duration: int, from_date: date | None = None, origin_id: str | None = None) -> Slot:
    scheduling.lock(s)
    scheduling.get_teacher(s, teacher_id)
    room = scheduling.get_room(s, room_id)
    scheduling.check_room(s, room, course)
    scheduling.check_open(s, room, weekday, start, duration)
    scheduling.check_available(s, teacher_id, room, weekday, start, duration)
    slot = Slot(term_id=term.id, course_id=course.id, teacher_id=teacher_id, room_id=room_id, weekday=weekday,
                start=start, duration=duration, origin_id=origin_id)
    s.add(slot)
    s.flush()
    dates = [d for d in calendar.teaching_dates(s, term, weekday) if d >= (from_date or term.starts)]
    if not dates:
        raise ApiError("no_lessons_left")
    for day in dates:
        concert = scheduling.concert_clash(s, day, start, duration, room_id, teacher_id)
        if not concert:
            scheduling.check_clashes(s, day, start, duration, room_id, teacher_id)
        s.add(Lesson(term_id=term.id, slot_id=slot.id, course_id=course.id, kind="regular", date=day, start=start,
                     duration=duration, room_id=room_id, teacher_id=teacher_id,
                     state="cancelled" if concert else "scheduled", cancelled_by="school" if concert else None))
    s.flush()
    return slot


def create_group_slot(s, course_id, term_id, teacher_id, room_id, weekday, start) -> Slot:
    course = s.get(Course, course_id)
    if course is None or course.kind != "group":
        raise not_found()
    term = calendar.get_term(s, term_id)
    # Mid-term, a new group starts with the next lesson.
    return create_slot(s, course, term, teacher_id, room_id, weekday, start, course.duration,
                       from_date=max(term.starts, clock.today()))


def recount(s, e: Enrolment) -> None:
    slot = s.get(Slot, e.slot_id)
    dates = calendar.teaching_dates(s, s.get(Term, e.term_id), slot.weekday)
    e.total_lessons = len(dates)
    e.billable_lessons = len([d for d in dates if d >= e.starts])


def _join(s, student_id: str, slot: Slot, status: str, starts: date, price_code: str, **kw) -> Enrolment:
    """Put a student into a slot's lessons from `starts` on."""
    s.flush()
    if s.scalar(select(Enrolment.id).where(Enrolment.slot_id == slot.id, Enrolment.student_id == student_id,
                                           Enrolment.status.in_(HOLDING))):
        raise ApiError("already_enrolled", 409)
    e = Enrolment(student_id=student_id, slot_id=slot.id, term_id=slot.term_id, status=status, starts=starts,
                  price_code=price_code, total_lessons=0, billable_lessons=0, **kw)
    recount(s, e)
    if e.billable_lessons == 0:
        raise ApiError("no_lessons_left")
    s.add(e)
    s.flush()
    rows = list(s.scalars(select(Lesson).where(Lesson.slot_id == slot.id, Lesson.date >= starts,
                                               Lesson.state != "removed")))
    for lesson in rows:
        if lesson.state == "scheduled":
            scheduling.check_clashes(s, lesson.date, lesson.start, lesson.duration, lesson.room_id,
                                     lesson.teacher_id, [student_id], exclude=lesson.id)
        s.add(Participant(lesson_id=lesson.id, student_id=student_id, enrolment_id=e.id))
    s.flush()
    return e


def _start_date(term: Term, wanted: date | None) -> date:
    starts = max(wanted or term.starts, term.starts, min(clock.today(), term.ends))
    if starts > term.ends:
        raise ApiError("outside_term")
    return starts


def _late(s, student_id: str) -> bool:
    """An invoice of the family is 30 days past due (billing tells us)."""
    return s.get(Family, s.get(Student, student_id).family_id).blocked


def _refuse_if_late(s, student_id: str, term: Term) -> None:
    """No place in a term that has not started for a family that is behind with payment."""
    if term.starts > clock.today() and _late(s, student_id):
        raise ApiError("unpaid_next_term", 403)


def _offered(s, app: Application, e: Enrolment) -> None:
    app.status, app.enrolment_id = "offered", e.id
    _came_back(s, app.student_id)
    slot = s.get(Slot, e.slot_id)
    course = s.get(Course, slot.course_id)
    student = s.get(Student, app.student_id)
    emit(s, "place.offered", {
        "family_id": student.family_id, "student_name": student.name, "course_cs": course.name_cs,
        "course_en": course.name_en, "teacher_name": s.get(Teacher, slot.teacher_id).name, "weekday": slot.weekday,
        "time": slot.start.strftime("%H:%M"), "date": e.starts})


def offer_individual(s, application_id, *, term_id, teacher_id, room_id, weekday, start, starts=None) -> Enrolment:
    scheduling.lock(s)
    app = get_application(s, application_id, "new", "trial", "waiting", "declined")
    course = s.get(Course, app.course_id)
    if course.kind != "individual":
        raise ApiError("wrong_status")
    term = calendar.get_term(s, term_id)
    _refuse_if_late(s, app.student_id, term)
    first = _start_date(term, starts)
    slot = create_slot(s, course, term, teacher_id, room_id, weekday, start, app.duration, from_date=first)
    e = _join(s, app.student_id, slot, "offered", first, f"individual_{app.duration}")
    _offered(s, app, e)
    return e


def offer_group(s, application_id, slot_id, starts=None) -> Enrolment:
    scheduling.lock(s)
    app = get_application(s, application_id, "new", "trial", "waiting", "declined")
    slot = s.get(Slot, slot_id)
    if slot is None or not slot.active or slot.course_id != app.course_id:
        raise not_found()
    course = s.get(Course, slot.course_id)
    term = s.get(Term, slot.term_id)
    _refuse_if_late(s, app.student_id, term)
    born = s.get(Student, app.student_id).birth_date
    at = max(term.starts, clock.today())
    age = at.year - born.year - ((at.month, at.day) < (born.month, born.day))
    if (course.age_min and age < course.age_min) or (course.age_max and age > course.age_max):
        raise ApiError("age_outside", age=age)
    if free_places(s, slot) < 1:
        raise ApiError("group_full", 409)
    e = _join(s, app.student_id, slot, "offered", _start_date(term, starts), course.price_code)
    _offered(s, app, e)
    return e


def free_places(s, slot: Slot) -> int:
    s.flush()
    taken = s.scalar(select(func.count()).select_from(Enrolment).where(
        Enrolment.slot_id == slot.id, Enrolment.status.in_((*HOLDING, "ended")),
        or_(Enrolment.ends >= clock.today(), Enrolment.ends.is_(None) & (Enrolment.status != "ended"))))
    return s.get(Course, slot.course_id).capacity - taken


def publish_enrolment(s, e: Enrolment) -> None:
    slot = s.get(Slot, e.slot_id)
    course = s.get(Course, slot.course_id)
    student = s.get(Student, e.student_id)
    term = s.get(Term, e.term_id)
    suffix = f" {slot.duration} min" if course.kind == "individual" else ""
    emit(s, "enrolment.saved", {
        "id": e.id, "family_id": student.family_id, "student_id": student.id, "student_name": student.name,
        "term_id": term.id, "year_id": term.year_id, "course_id": course.id,
        "course_name_cs": course.name_cs + suffix, "course_name_en": course.name_en + suffix,
        "price_code": e.price_code, "teacher_id": slot.teacher_id, "total_lessons": e.total_lessons,
        "billable_lessons": e.billable_lessons, "status": e.status, "starts": e.starts})


def _publish_lessons_of(s, e: Enrolment) -> None:
    for _, lesson in lessons.participants_of(s, e.id):
        lessons.publish(s, lesson)


def _leave(s, e: Enrolment, from_date: date | None = None) -> None:
    """Take the student out of the slot's lessons; free the slot if nobody is left."""
    s.flush()
    query = select(Participant, Lesson).join(Lesson, Lesson.id == Participant.lesson_id).where(
        Participant.enrolment_id == e.id, Participant.makes_up.is_(None), Participant.mark.is_(None),
        Participant.refunded.is_(False))
    if from_date:
        query = query.where(Lesson.date >= from_date)
    gone = [(p, lesson) for p, lesson in s.execute(query)
            if not s.scalar(select(Participant.id).where(Participant.makes_up == p.id).limit(1))]
    for p, lesson in gone:
        s.delete(p)
    s.flush()
    slot = s.get(Slot, e.slot_id)
    course = s.get(Course, slot.course_id)
    others = s.scalar(select(func.count()).select_from(Enrolment).where(
        Enrolment.slot_id == slot.id, Enrolment.id != e.id, Enrolment.status.in_(HOLDING)))
    for _, lesson in gone:
        lessons.publish(s, lesson)
    if course.kind == "individual" and not others:
        # An individual time exists only for its student: release room and teacher.
        for _, lesson in gone:
            if not lessons.participants(s, lesson.id):
                s.delete(lesson)
        if not lessons.participants_of(s, e.id):
            slot.active = False
    s.flush()


def _offer_of(s, enrolment_id: str, *allowed: str) -> Enrolment:
    e = s.get(Enrolment, enrolment_id, with_for_update=True)
    if e is None:
        raise not_found()
    if e.status not in allowed:
        raise ApiError("wrong_status")
    return e


def _application_of(s, e: Enrolment, status: str) -> None:
    for app in s.scalars(select(Application).where(Application.enrolment_id == e.id)):
        app.status = status


def accept(s, enrolment_id: str) -> None:
    scheduling.lock(s)
    e = _offer_of(s, enrolment_id, "offered")
    term = s.get(Term, e.term_id)
    if clock.today() > term.ends:
        raise ApiError("too_late")
    _refuse_if_late(s, e.student_id, term)
    if clock.today() > e.starts:
        # Answered after the first date: pay only for what is still ahead.
        for p, lesson in lessons.participants_of(s, e.id):
            if lesson.date < clock.today():
                s.delete(p)
        e.starts = clock.today()
        recount(s, e)
        if e.billable_lessons == 0:
            raise ApiError("no_lessons_left")
    e.status = "active"
    _application_of(s, e, "accepted")
    publish_enrolment(s, e)
    _publish_lessons_of(s, e)


def decline(s, enrolment_id: str) -> None:
    scheduling.lock(s)
    e = _offer_of(s, enrolment_id, "offered")
    e.status = "declined"
    _application_of(s, e, "declined")
    _leave(s, e)


def end(s, enrolment_id: str, last_day: date) -> None:
    """A student stops. Lessons after `last_day` go away; no money is returned."""
    scheduling.lock(s)
    e = _offer_of(s, enrolment_id, "active", "awaiting", "offered")
    previous = e.status
    e.ends = last_day
    e.status = "ended" if previous == "active" else "declined"
    _leave(s, e, last_day + timedelta(1))
    dates = calendar.teaching_dates(s, s.get(Term, e.term_id), s.get(Slot, e.slot_id).weekday)
    e.billable_lessons = len([d for d in dates if e.starts <= d <= last_day])
    if previous == "active":
        publish_enrolment(s, e)
    else:
        _application_of(s, e, "withdrawn")


def _tell(s, type_: str, e: Enrolment, day: date) -> None:
    slot = s.get(Slot, e.slot_id)
    course = s.get(Course, slot.course_id)
    student = s.get(Student, e.student_id)
    emit(s, type_, {
        "family_id": student.family_id, "student_name": student.name, "course_cs": course.name_cs,
        "course_en": course.name_en, "teacher_name": s.get(Teacher, slot.teacher_id).name, "weekday": slot.weekday,
        "time": slot.start.strftime("%H:%M"), "date": day})


def open_reenrolment(s, from_term_id: str, to_term_id: str, confirm_by: date) -> dict:
    """Offer every current student the same time and teacher in the next term."""
    scheduling.lock(s)
    source, target = calendar.get_term(s, from_term_id), calendar.get_term(s, to_term_id)
    if target.starts <= source.ends or confirm_by < clock.today() or confirm_by >= target.starts:
        raise ApiError("bad_dates")
    asked, held, failed = 0, 0, []
    rows = s.scalars(select(Enrolment).where(Enrolment.term_id == source.id, Enrolment.status == "active",
                                             Enrolment.ends.is_(None)))
    for old in list(rows):
        if s.scalar(select(Enrolment.id).where(Enrolment.previous_id == old.id)):
            continue
        old_slot = s.get(Slot, old.slot_id)
        try:
            with s.begin_nested():
                slot = s.scalar(select(Slot).where(Slot.term_id == target.id, Slot.origin_id == old_slot.id,
                                                   Slot.active.is_(True)))
                if slot is None:
                    slot = create_slot(s, s.get(Course, old_slot.course_id), target, old_slot.teacher_id,
                                       old_slot.room_id, old_slot.weekday, old_slot.start, old_slot.duration,
                                       origin_id=old_slot.id)
                new = _join(s, old.student_id, slot, "awaiting", target.starts, old.price_code,
                            confirm_by=confirm_by, previous_id=old.id)
                # A late family keeps the time until the date, but gets no offer yet.
                late = _late(s, new.student_id)
                _tell(s, "reenrolment.held" if late else "reenrolment.asked", new, confirm_by)
            held += late
            asked += not late
        except ApiError as error:
            failed.append({"student": s.get(Student, old.student_id).name, "code": error.code})
    return {"asked": asked, "held": held, "failed": failed}


def confirm(s, enrolment_id: str) -> None:
    scheduling.lock(s)
    e = _offer_of(s, enrolment_id, "awaiting")
    if clock.today() > e.confirm_by:
        raise ApiError("too_late")
    _refuse_if_late(s, e.student_id, s.get(Term, e.term_id))
    e.status = "active"
    publish_enrolment(s, e)
    _publish_lessons_of(s, e)


def set_late(s, family_id: str, late: bool) -> None:
    """A family fell behind or caught up: say so for every place it has not answered yet."""
    scheduling.lock(s)  # not while re-enrolment is being opened
    family = s.get(Family, family_id)
    if family is None or family.blocked == late:
        return
    family.blocked = late
    unanswered = select(Enrolment).join(Student, Student.id == Enrolment.student_id).where(
        Student.family_id == family_id, Enrolment.status == "awaiting", Enrolment.confirm_by >= clock.today())
    for e in s.scalars(unanswered):
        _tell(s, "reenrolment.held" if late else "reenrolment.asked", e, e.confirm_by)


def going_on(s, term_id: str) -> list[tuple[Enrolment, bool]]:
    """Every student asked to go on into this term, and whether the family is behind with payment."""
    rows = s.execute(select(Enrolment, Family.blocked)
                     .join(Student, Student.id == Enrolment.student_id)
                     .join(Family, Family.id == Student.family_id)
                     .where(Enrolment.term_id == term_id, Enrolment.previous_id.is_not(None))
                     .order_by(Student.name, Enrolment.id))
    return [(e, blocked) for e, blocked in rows]


def stop(s, enrolment_id: str) -> None:
    """The family says it will not go on."""
    scheduling.lock(s)
    e = _offer_of(s, enrolment_id, "awaiting")
    e.status = "lapsed"
    _leave(s, e)


def lapse_unconfirmed(s) -> None:
    scheduling.lock(s)
    for e in list(s.scalars(select(Enrolment).where(Enrolment.status == "awaiting",
                                                    Enrolment.confirm_by < clock.today()))):
        _tell(s, "place.lapsed", e, e.confirm_by)
        e.status = "lapsed"
        _leave(s, e)


def change_place(s, enrolment_id: str, *, from_date: date, teacher_id=None, room_id=None, weekday=None, start=None,
                 slot_id=None) -> None:
    """Another time, teacher, room or group from `from_date`. The same place at the same
    price: nothing is invoiced again and no money moves."""
    scheduling.lock(s)
    e = _offer_of(s, enrolment_id, "active", "awaiting", "offered")
    old = s.get(Slot, e.slot_id)
    course = s.get(Course, old.course_id)
    term = s.get(Term, e.term_id)
    first = max(from_date, e.starts, clock.today())
    if first > term.ends or e.ends:
        raise ApiError("outside_term")
    # Lessons still ahead that carry nothing yet (no mark, no make-up) move over.
    moving = [(p, x) for p, x in lessons.participants_of(s, e.id)
              if x.date >= first and not lessons.started(x) and x.state == "scheduled" and p.mark is None]
    for p, _ in moving:
        s.delete(p)
    s.flush()
    for _, x in moving:
        if not lessons.participants(s, x.id):
            x.state = "removed"
        lessons.publish(s, x)
    s.flush()
    if course.kind == "group":
        new = s.get(Slot, slot_id) if slot_id else None
        if new is None or not new.active or new.id == old.id or new.course_id != course.id or new.term_id != term.id:
            raise ApiError("invalid", fields="slot_id")
        if free_places(s, new) < 1:
            raise ApiError("group_full", 409)
    else:
        if None in (teacher_id, room_id, weekday, start):
            raise ApiError("invalid", fields="teacher_id, room_id, weekday, start")
        old.active = False  # before the new one, so the two do not clash
        new = create_slot(s, course, term, teacher_id, room_id, weekday, start, old.duration, from_date=first)
    rows = s.scalars(select(Lesson).where(Lesson.slot_id == new.id, Lesson.date >= first, Lesson.state != "removed")
                     .order_by(Lesson.date))
    for x in list(rows):
        if lessons.started(x):
            continue
        if x.state == "scheduled":
            scheduling.check_clashes(s, x.date, x.start, x.duration, x.room_id, x.teacher_id, [e.student_id],
                                     exclude=x.id)
        if not s.scalar(select(Participant.id).where(Participant.lesson_id == x.id,
                                                     Participant.student_id == e.student_id)):
            s.add(Participant(lesson_id=x.id, student_id=e.student_id, enrolment_id=e.id))
        s.flush()
        lessons.publish(s, x)
    e.slot_id = new.id
    if e.status == "active":
        publish_enrolment(s, e)
