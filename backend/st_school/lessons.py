"""Lessons, attendance, cancellations, make-up lessons and money back."""
from datetime import date, datetime, time

from sqlalchemy import delete, select

from st_common import clock
from st_common.errors import ApiError, not_found
from st_common.events import emit

from . import calendar, scheduling
from .models import (ClosedMonth, Course, DayOff, Enrolment, Family, FreeTime, Lesson, Participant, Slot, Student,
                     Teacher, Term)

MARKS = ("attended", "excused", "not_excused", "teacher_cancelled")
TAUGHT = ("attended", "excused", "not_excused")
NOTICE_HOURS = 24


# ---------- reading ----------

def participants(s, lesson_id: str) -> list[Participant]:
    return list(s.scalars(select(Participant).where(Participant.lesson_id == lesson_id)))


def participants_of(s, enrolment_id: str) -> list[tuple[Participant, Lesson]]:
    s.flush()
    rows = s.execute(select(Participant, Lesson).join(Lesson, Lesson.id == Participant.lesson_id)
                     .where(Participant.enrolment_id == enrolment_id, Lesson.kind == "regular",
                            Lesson.state != "removed")
                     .order_by(Lesson.date, Lesson.start))
    return [(p, lesson) for p, lesson in rows]


def counted(s, p: Participant) -> bool:
    """Offered and unconfirmed places are reserved but are not yet real lessons."""
    return p.enrolment_id is None or s.get(Enrolment, p.enrolment_id).status in ("active", "ended")


def started(lesson: Lesson) -> bool:
    return datetime.combine(lesson.date, lesson.start) <= clock.now()


def month_closed(s, day: date) -> bool:
    return s.get(ClosedMonth, (day.year, day.month)) is not None


def pay_state(s, lesson: Lesson) -> str:
    if lesson.state == "removed":
        return "removed"
    rows = [p for p in participants(s, lesson.id) if counted(s, p)]
    if not rows:
        return "removed"
    if lesson.state == "cancelled":
        return "cancelled"
    if any(p.mark is None for p in rows):
        return "unmarked"
    return "taught" if any(p.mark in TAUGHT for p in rows) else "cancelled"


def publish(s, lesson: Lesson) -> None:
    """Tell billing what it needs to count the teacher's pay."""
    s.flush()
    course = s.get(Course, lesson.course_id)
    group = lesson.kind == "regular" and course.kind == "group"
    emit(s, "lesson.saved", {
        "id": lesson.id, "teacher_id": lesson.teacher_id, "teacher_name": s.get(Teacher, lesson.teacher_id).name,
        "date": lesson.date, "minutes": lesson.duration, "kind": "group" if group else "individual",
        "state": pay_state(s, lesson)})


def notice(s, type_: str, lesson: Lesson, participant: Participant, **extra) -> None:
    student = s.get(Student, participant.student_id)
    course = s.get(Course, lesson.course_id)
    emit(s, type_, {
        "family_id": student.family_id, "student_name": student.name, "date": lesson.date,
        "time": lesson.start.strftime("%H:%M"), "teacher_name": s.get(Teacher, lesson.teacher_id).name,
        "course_cs": course.name_cs, "course_en": course.name_en, **extra})


# ---------- attendance ----------

def _own(s, family_id: str, participant_id: str) -> tuple[Participant, Lesson]:
    p = s.get(Participant, participant_id)
    if p is None or s.get(Student, p.student_id).family_id != family_id or not counted(s, p):
        raise not_found()
    return p, s.get(Lesson, p.lesson_id)


def excuse(s, family_id: str, participant_id: str) -> None:
    scheduling.lock(s)
    p, lesson = _own(s, family_id, participant_id)
    if lesson.state != "scheduled" or started(lesson) or p.mark is not None:
        raise ApiError("cannot_excuse")
    in_time = clock.hours_until(lesson.date, lesson.start) >= NOTICE_HOURS
    if lesson.kind == "makeup" and in_time:
        # The booking is simply given back; the right to a make-up stays.
        lesson.state, lesson.cancelled_by = "cancelled", "family"
        _release_free_time(s, lesson, keep=True)
    else:
        p.mark = "excused" if in_time else "not_excused"
    publish(s, lesson)


def mark(s, teacher_id: str, participant_id: str, value: str | None, note: str | None) -> None:
    scheduling.lock(s)
    p = s.get(Participant, participant_id)
    lesson = s.get(Lesson, p.lesson_id) if p else None
    if lesson is None or lesson.teacher_id != teacher_id or lesson.state == "removed" or not counted(s, p):
        raise not_found()
    if note is not None:
        p.note = note.strip()
    if value is None or value == p.mark:
        return
    if value not in MARKS:
        raise ApiError("invalid", fields="mark")
    if month_closed(s, lesson.date):
        raise ApiError("month_closed")
    if p.refunded:
        raise ApiError("already_refunded")
    if value == "teacher_cancelled":
        cancel(s, lesson.id, by="teacher", marked=True)
        return
    if not started(lesson):
        raise ApiError("not_yet")
    if lesson.state == "cancelled":
        # A marked "cancelled by the teacher" may be corrected, an office cancellation may not.
        if p.mark != "teacher_cancelled":
            raise ApiError("lesson_cancelled")
        scheduling.check_clashes(s, lesson.date, lesson.start, lesson.duration, lesson.room_id, lesson.teacher_id,
                                 exclude=lesson.id)
        lesson.state, lesson.cancelled_by = "scheduled", None
        for other in participants(s, lesson.id):
            if other.mark == "teacher_cancelled":
                other.mark = None
    p.mark = value
    publish(s, lesson)


# ---------- cancelling and moving ----------

def cancel(s, lesson_id: str, by: str, marked: bool = False) -> bool:
    scheduling.lock(s)
    lesson = s.get(Lesson, lesson_id)
    if lesson is None:
        raise not_found()
    if lesson.state != "scheduled":
        return False
    if month_closed(s, lesson.date):
        raise ApiError("month_closed")
    people = participants(s, lesson.id)
    if not marked and any(p.mark == "attended" for p in people):
        raise ApiError("already_held")
    if any(p.refunded for p in people):
        raise ApiError("already_refunded")
    lesson.state, lesson.cancelled_by = "cancelled", by
    if marked:
        for p in people:
            p.mark = "teacher_cancelled"
    _release_free_time(s, lesson, keep=False)
    for p in people:
        if counted(s, p) or p.enrolment_id and s.get(Enrolment, p.enrolment_id).status == "awaiting":
            notice(s, "lesson.cancelled", lesson, p, by=by, same_day=lesson.date == clock.today() and not started(lesson))
    publish(s, lesson)
    return True


def cancel_teacher_days(s, teacher_id: str, first: date, last: date) -> int:
    """The teacher is ill: every lesson of those days, in one step."""
    scheduling.lock(s)
    if last < first or (last - first).days > 120:
        raise ApiError("bad_dates")
    rows = s.scalars(select(Lesson).where(Lesson.teacher_id == teacher_id, Lesson.state == "scheduled",
                                          Lesson.date >= first, Lesson.date <= last)
                     .order_by(Lesson.date, Lesson.start))
    count = 0
    for lesson in list(rows):
        if not any(p.mark in ("attended", "not_excused") for p in participants(s, lesson.id)):
            count += cancel(s, lesson.id, by="teacher")
    s.execute(delete(FreeTime).where(FreeTime.teacher_id == teacher_id, FreeTime.lesson_id.is_(None),
                                     FreeTime.date >= first, FreeTime.date <= last))
    return count


def to_move(s) -> list[Lesson]:
    """Cancelled group lessons that still need another date."""
    s.flush()
    return list(s.scalars(select(Lesson).join(Course, Course.id == Lesson.course_id)
                          .where(Course.kind == "group", Lesson.kind == "regular", Lesson.state == "cancelled")
                          .order_by(Lesson.date)))


def move(s, lesson_id: str, day: date, start: time, room_id: str) -> None:
    scheduling.lock(s)
    lesson = s.get(Lesson, lesson_id)
    if lesson is None:
        raise not_found()
    course = s.get(Course, lesson.course_id)
    term = s.get(Term, lesson.term_id)
    if lesson.kind != "regular" or lesson.state == "removed":
        raise ApiError("cannot_move")
    if lesson.state == "scheduled" and (started(lesson) or any(p.mark for p in participants(s, lesson.id))):
        raise ApiError("cannot_move")
    if month_closed(s, lesson.date) or month_closed(s, day):
        raise ApiError("month_closed")
    if not term.starts <= day <= term.ends:
        raise ApiError("outside_term")
    if calendar.is_day_off(s, term, day):
        raise ApiError("day_off")
    if datetime.combine(day, start) <= clock.now():
        raise ApiError("in_past")
    room = scheduling.get_room(s, room_id)
    scheduling.check_room(s, room, course)
    scheduling.check_open(s, room, day.weekday(), start, lesson.duration)
    scheduling.check_available(s, lesson.teacher_id, room, day.weekday(), start, lesson.duration)
    people = participants(s, lesson.id)
    scheduling.check_clashes(s, day, start, lesson.duration, room_id, lesson.teacher_id,
                             [p.student_id for p in people], exclude=lesson.id)
    lesson.date, lesson.start, lesson.room_id = day, start, room_id
    lesson.state, lesson.cancelled_by = "scheduled", None
    for p in people:
        p.mark = None
    publish(s, lesson)


# ---------- make-up lessons ----------

def _attempts(s, participant_id: str) -> list[tuple[Participant, Lesson]]:
    rows = s.execute(select(Participant, Lesson).join(Lesson, Lesson.id == Participant.lesson_id)
                     .where(Participant.makes_up == participant_id))
    return [(p, lesson) for p, lesson in rows]


def _covered(s, p: Participant) -> bool:
    return any(lesson.state == "scheduled" for _, lesson in _attempts(s, p.id))


def entitlement(s, p: Participant, lesson: Lesson) -> str | None:
    """'owed' (teacher or school cancelled), 'excused' (one per course and term) or None."""
    s.flush()
    if (lesson.kind != "regular" or p.refunded or p.enrolment_id is None or not counted(s, p)
            or s.get(Course, lesson.course_id).kind != "individual" or _covered(s, p)):
        return None
    if lesson.state == "cancelled" or any(m.state == "cancelled" and m.cancelled_by in ("teacher", "school")
                                          for _, m in _attempts(s, p.id)):
        return "owed"
    if lesson.state != "scheduled" or p.mark != "excused":
        return None
    for other, other_lesson in participants_of(s, p.enrolment_id):
        if other.id != p.id and other.mark == "excused" and other_lesson.state == "scheduled" and _covered(s, other):
            return None
    return "excused"


def entitlements(s, family_id: str) -> list[tuple[Participant, Lesson, str]]:
    s.flush()
    rows = s.execute(select(Participant, Lesson).join(Lesson, Lesson.id == Participant.lesson_id)
                     .join(Student, Student.id == Participant.student_id)
                     .join(Term, Term.id == Lesson.term_id)
                     .where(Student.family_id == family_id, Term.ends >= clock.today(), Lesson.kind == "regular")
                     .order_by(Lesson.date))
    return [(p, lesson, why) for p, lesson in rows if (why := entitlement(s, p, lesson))]


def _check_free_slot(s, ft_teacher, room_id, day, start, duration) -> None:
    for other in s.scalars(select(FreeTime).where(FreeTime.date == day, FreeTime.lesson_id.is_(None))):
        if (other.teacher_id == ft_teacher or other.room_id == room_id) and scheduling.overlaps(
                start, duration, other.start, other.duration):
            raise ApiError("free_time_overlap", 409)


def offer_free_time(s, teacher_id: str, room_id: str, day: date, start: time, duration: int) -> FreeTime:
    scheduling.lock(s)
    scheduling.get_teacher(s, teacher_id)
    if duration not in (30, 45, 60):
        raise ApiError("invalid", fields="duration")
    if datetime.combine(day, start) <= clock.now():
        raise ApiError("in_past")
    term = s.scalar(select(Term).where(Term.starts <= day, Term.ends >= day))
    if term is None:
        raise ApiError("outside_term")
    if calendar.is_day_off(s, term, day):
        raise ApiError("day_off")
    room = scheduling.get_room(s, room_id)
    scheduling.check_open(s, room, day.weekday(), start, duration)
    scheduling.check_clashes(s, day, start, duration, room_id, teacher_id)
    _check_free_slot(s, teacher_id, room_id, day, start, duration)
    ft = FreeTime(teacher_id=teacher_id, room_id=room_id, date=day, start=start, duration=duration)
    s.add(ft)
    s.flush()
    return ft


def _release_free_time(s, lesson: Lesson, keep: bool) -> None:
    if lesson.kind != "makeup":
        return
    for ft in s.scalars(select(FreeTime).where(FreeTime.lesson_id == lesson.id)):
        if keep:
            ft.lesson_id = None
        else:
            s.delete(ft)


def free_times_for(s, p: Participant, lesson: Lesson) -> list[FreeTime]:
    """The child's own teacher, long enough ahead, in the same term, in a suitable room."""
    teacher_id = s.get(Slot, s.get(Enrolment, p.enrolment_id).slot_id).teacher_id
    term = s.get(Term, lesson.term_id)
    course = s.get(Course, lesson.course_id)
    out = []
    for ft in s.scalars(select(FreeTime).where(
            FreeTime.teacher_id == teacher_id, FreeTime.lesson_id.is_(None), FreeTime.duration == lesson.duration,
            FreeTime.date >= clock.today(), FreeTime.date <= term.ends).order_by(FreeTime.date, FreeTime.start)):
        try:
            scheduling.check_room(s, scheduling.get_room(s, ft.room_id), course)
            scheduling.check_clashes(s, ft.date, ft.start, ft.duration, ft.room_id, teacher_id, [p.student_id])
        except ApiError:
            continue
        if clock.hours_until(ft.date, ft.start) >= NOTICE_HOURS:
            out.append(ft)
    return out


def book(s, family_id: str, participant_id: str, free_time_id: str) -> Participant:
    scheduling.lock(s)
    p, lesson = _own(s, family_id, participant_id)
    if s.get(Family, family_id).blocked:
        raise ApiError("unpaid_block", 403)
    if entitlement(s, p, lesson) is None:
        raise ApiError("no_make_up")
    ft = s.get(FreeTime, free_time_id)
    if ft is None or ft.lesson_id is not None:
        raise ApiError("time_taken", 409)
    if clock.hours_until(ft.date, ft.start) < NOTICE_HOURS:
        raise ApiError("too_late")
    term = s.get(Term, lesson.term_id)
    teacher_id = s.get(Slot, s.get(Enrolment, p.enrolment_id).slot_id).teacher_id
    if ft.teacher_id != teacher_id or not term.starts <= ft.date <= term.ends or ft.duration != lesson.duration:
        raise ApiError("time_not_offered")
    scheduling.check_room(s, scheduling.get_room(s, ft.room_id), s.get(Course, lesson.course_id))
    scheduling.check_clashes(s, ft.date, ft.start, ft.duration, ft.room_id, teacher_id, [p.student_id])
    makeup = Lesson(term_id=lesson.term_id, course_id=lesson.course_id, kind="makeup", date=ft.date, start=ft.start,
                    duration=ft.duration, room_id=ft.room_id, teacher_id=teacher_id)
    s.add(makeup)
    s.flush()
    new = Participant(lesson_id=makeup.id, student_id=p.student_id, enrolment_id=p.enrolment_id, makes_up=p.id)
    s.add(new)
    ft.lesson_id = makeup.id
    s.flush()
    notice(s, "makeup.booked", makeup, new)
    publish(s, makeup)
    return new


def run_refunds(s) -> None:
    """After a term ends: money back for cancelled individual lessons never made up."""
    scheduling.lock(s)
    rows = s.execute(select(Participant, Lesson).join(Lesson, Lesson.id == Participant.lesson_id)
                     .join(Term, Term.id == Lesson.term_id)
                     .join(Course, Course.id == Lesson.course_id)
                     .where(Term.ends < clock.today(), Lesson.kind == "regular", Course.kind == "individual",
                            Participant.refunded.is_(False), Participant.enrolment_id.is_not(None))
                     .order_by(Lesson.date))
    for p, lesson in list(rows):
        # entitlement() is "owed" only while no make-up is booked or held.
        if entitlement(s, p, lesson) != "owed":
            continue
        p.refunded = True
        emit(s, "refund.due", {
            "lesson_id": lesson.id, "enrolment_id": p.enrolment_id, "term_id": lesson.term_id, "date": lesson.date,
            "family_id": s.get(Student, p.student_id).family_id})


# ---------- days off entered after the timetable was made ----------

def _in_year(s, year_id, starts, ends, state):
    return list(s.scalars(select(Lesson).join(Term, Term.id == Lesson.term_id)
                          .where(Term.year_id == year_id, Lesson.date >= starts, Lesson.date <= ends,
                                 Lesson.state == state)))


def apply_days_off(s, year_id: str, starts: date, ends: date) -> None:
    scheduling.lock(s)
    touched = set()
    for lesson in _in_year(s, year_id, starts, ends, "scheduled"):
        if any(p.mark in ("attended", "not_excused") for p in participants(s, lesson.id)):
            raise ApiError("already_held")
        if lesson.kind == "regular":
            lesson.state = "removed"
            touched.add(lesson.slot_id)
            publish(s, lesson)
        else:
            cancel(s, lesson.id, by="school")
    s.execute(delete(FreeTime).where(FreeTime.lesson_id.is_(None), FreeTime.date >= starts, FreeTime.date <= ends))
    _recount(s, touched)


def restore_removed(s, year_id: str, starts: date, ends: date) -> None:
    scheduling.lock(s)
    touched = set()
    for lesson in _in_year(s, year_id, starts, ends, "removed"):
        if calendar.is_day_off(s, s.get(Term, lesson.term_id), lesson.date):
            continue
        scheduling.check_clashes(s, lesson.date, lesson.start, lesson.duration, lesson.room_id, lesson.teacher_id,
                                 [p.student_id for p in participants(s, lesson.id)], exclude=lesson.id)
        lesson.state = "scheduled"
        touched.add(lesson.slot_id)
        publish(s, lesson)
    _recount(s, touched)


def _recount(s, slot_ids: set) -> None:
    from . import joining

    s.flush()
    for e in s.scalars(select(Enrolment).where(Enrolment.slot_id.in_(slot_ids),
                                               Enrolment.status.in_(("offered", "awaiting", "active")))):
        joining.recount(s, e)
        if e.status == "active":
            joining.publish_enrolment(s, e)
