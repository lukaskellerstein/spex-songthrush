"""Families, what a teacher may see, data export and erasure."""
from datetime import date, time, timedelta

from sqlalchemy import delete, select

from st_common import clock
from st_common.errors import ApiError, not_found
from st_common.events import emit

from .models import (Application, Availability, Concert, Course, Enrolment, Family, FreeTime, Lesson, Participant,
                     ProgramItem, Slot, Student, SummerBooking, SummerCourse,
                     Teacher, Term)


def publish_family(s, f: Family) -> None:
    emit(s, "family.saved", {"id": f.id, "name": f.name, "email": f.email, "phone": f.phone, "language": f.language})


def create_family(s, name: str, email: str, phone: str, language: str, id: str | None = None) -> Family:
    email = email.strip().lower()
    if s.scalar(select(Family.id).where(Family.email == email)):
        raise ApiError("email_taken", 409)
    f = Family(name=name.strip(), email=email, phone=phone.strip(), language="en" if language == "en" else "cs",
               **({"id": id} if id else {}))
    s.add(f)
    s.flush()
    publish_family(s, f)
    return f


def update_family(s, family_id: str, **changes) -> Family:
    f = s.get(Family, family_id)
    if f is None:
        raise not_found()
    if email := changes.get("email"):
        changes["email"] = email = email.strip().lower()
        if s.scalar(select(Family.id).where(Family.email == email, Family.id != f.id)):
            raise ApiError("email_taken", 409)
    for key, value in changes.items():
        if value is not None:
            setattr(f, key, value)
    s.flush()
    publish_family(s, f)
    return f


def add_availability(s, teacher_id: str, building_id: str, weekday: int, starts: time, ends: time) -> None:
    if ends <= starts or not 0 <= weekday <= 6:
        raise ApiError("bad_times")
    s.add(Availability(teacher_id=teacher_id, building_id=building_id, weekday=weekday, starts=starts, ends=ends))
    s.flush()


def student_ids_of_teacher(s, teacher_id: str) -> set[str]:
    """Own students: a running or reserved weekly place, or a trial or lesson still ahead."""
    s.flush()
    placed = s.scalars(select(Enrolment.student_id).join(Slot, Slot.id == Enrolment.slot_id)
                       .where(Slot.teacher_id == teacher_id, Enrolment.status.in_(("active", "awaiting")),
                              (Enrolment.ends.is_(None)) | (Enrolment.ends >= clock.today())))
    ahead = s.scalars(select(Participant.student_id).join(Lesson, Lesson.id == Participant.lesson_id)
                      .where(Lesson.teacher_id == teacher_id, Lesson.date >= clock.today() - timedelta(7),
                             Lesson.kind.in_(("trial", "makeup")), Lesson.state == "scheduled"))
    return set(placed) | set(ahead)


def teacher_students(s, teacher_id: str) -> list[dict]:
    out = []
    for student_id in student_ids_of_teacher(s, teacher_id):
        student = s.get(Student, student_id)
        family = s.get(Family, student.family_id)
        notes = s.execute(select(Lesson.date, Participant.note).join(Participant, Participant.lesson_id == Lesson.id)
                          .where(Participant.student_id == student_id, Lesson.teacher_id == teacher_id,
                                 Participant.note != "").order_by(Lesson.date.desc()))
        out.append({"id": student.id, "name": student.name, "parent_phone": family.phone,
                    "parent_email": family.email, "notes": [{"date": d, "note": n} for d, n in notes]})
    return sorted(out, key=lambda x: x["name"])


def mark_left(s, family_id: str, left_on: date) -> None:
    from . import joining

    f = s.get(Family, family_id)
    if f is None:
        raise not_found()
    ids = select(Student.id).where(Student.family_id == family_id)
    for e in list(s.scalars(select(Enrolment).where(Enrolment.student_id.in_(ids),
                                                    Enrolment.status.in_(joining.HOLDING)))):
        joining.end(s, e.id, left_on)
    for a in s.scalars(select(Application).where(Application.student_id.in_(ids),
                                                 Application.status.in_(joining.OPEN))):
        a.status = "withdrawn"
    f.left_on = left_on


def departed_since(s, f: Family) -> date | None:
    """The day the family left, or None while it is still with us.

    Marked by the office, or simply gone: no place in a term that has not ended
    and no open application (the waiting list counts as open).
    """
    from . import joining, summer

    mine = select(Student.id).where(Student.family_id == f.id)
    places = list(s.execute(select(Enrolment, Term).join(Term, Term.id == Enrolment.term_id)
                            .where(Enrolment.student_id.in_(mine))))
    current = any(e.status in joining.HOLDING and e.ends is None and term.ends >= clock.today()
                  for e, term in places)
    summers = list(s.execute(select(SummerBooking, SummerCourse).join(SummerCourse)
                             .where(SummerBooking.student_id.in_(mine))))
    attended = [summer.last_day(c) for b, c in summers if b.status == "booked"]
    current = current or any(day >= clock.today() for day in attended)
    if f.left_on:
        return None if current else max([f.left_on, *attended])
    applications = list(s.scalars(select(Application).where(Application.student_id.in_(mine))))
    if current or any(a.status in joining.OPEN for a in applications):
        return None
    days = [e.ends or term.ends for e, term in places] + [a.created_at.date() for a in applications]
    days += attended + [b.created_at.date() for b, _ in summers]
    return max(days) if days else None


def erase_departed(s) -> None:
    """One year after a family left, its data goes (invoices are billing's and stay)."""
    today = clock.today()
    for f in list(s.scalars(select(Family))):
        since = departed_since(s, f)
        if since is None:
            continue
        year_later = since.replace(year=since.year + 1, day=min(since.day, 28) if since.month == 2 else since.day)
        if today < year_later:
            continue
        ids = list(s.scalars(select(Student.id).where(Student.family_id == f.id)))
        trial_lessons = list(s.scalars(select(Participant.lesson_id).where(Participant.student_id.in_(ids))))
        s.execute(delete(ProgramItem).where(ProgramItem.student_id.in_(ids)))
        s.execute(delete(Participant).where(Participant.student_id.in_(ids)))
        s.execute(delete(Application).where(Application.student_id.in_(ids)))
        s.execute(delete(SummerBooking).where(SummerBooking.student_id.in_(ids)))
        s.execute(delete(Enrolment).where(Enrolment.student_id.in_(ids)))
        s.execute(delete(Student).where(Student.family_id == f.id))
        emit(s, "family.erased", {"id": f.id})
        s.delete(f)
        s.flush()


def export(s, family_id: str) -> dict:
    """Everything the school service keeps about one family."""
    def row(obj):
        return {c.name: getattr(obj, c.name) for c in obj.__table__.columns}

    f = s.get(Family, family_id)
    students = []
    for st in s.scalars(select(Student).where(Student.family_id == family_id)):
        taken = s.execute(select(Lesson, Participant, Course.name_cs, Teacher.name)
                          .join(Participant, Participant.lesson_id == Lesson.id)
                          .join(Course, Course.id == Lesson.course_id).join(Teacher, Teacher.id == Lesson.teacher_id)
                          .where(Participant.student_id == st.id).order_by(Lesson.date))
        concerts = s.execute(select(Concert.title, Concert.date, ProgramItem.piece)
                             .join(ProgramItem, ProgramItem.concert_id == Concert.id)
                             .where(ProgramItem.student_id == st.id))
        summers = s.execute(select(SummerBooking, SummerCourse).join(SummerCourse)
                            .where(SummerBooking.student_id == st.id).order_by(SummerCourse.first_day))
        students.append({
            **row(st),
            "summer_courses": [{"first_day": c.first_day, "price": c.price, "status": b.status,
                                "booked_on": b.created_at} for b, c in summers],
            "applications": [row(a) for a in s.scalars(select(Application).where(Application.student_id == st.id))],
            "enrolments": [row(e) for e in s.scalars(select(Enrolment).where(Enrolment.student_id == st.id))],
            "lessons": [{"date": lesson.date, "start": lesson.start, "kind": lesson.kind, "course": course,
                         "teacher": teacher, "state": lesson.state, "mark": p.mark, "note": p.note}
                        for lesson, p, course, teacher in taken],
            "concerts": [{"title": t, "date": d, "piece": piece} for t, d, piece in concerts],
        })
    return {"family": row(f) if f else None, "students": students}
