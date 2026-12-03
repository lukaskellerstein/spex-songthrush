"""How rows are shown to the web UI."""
from sqlalchemy import select

from . import lessons
from .models import Course, Enrolment, Lesson, Participant, Room, Slot, Student, Teacher, Term


def row(obj) -> dict:
    return {c.name: getattr(obj, c.name) for c in obj.__table__.columns}


def lesson(s, x: Lesson, with_people: bool = True) -> dict:
    course = s.get(Course, x.course_id)
    out = {**row(x), "course_cs": course.name_cs, "course_en": course.name_en, "course_kind": course.kind,
           "teacher_name": s.get(Teacher, x.teacher_id).name, "room_name": s.get(Room, x.room_id).name,
           "started": lessons.started(x), "month_closed": lessons.month_closed(s, x.date)}
    if with_people:
        out["participants"] = [
            {"id": p.id, "student_id": p.student_id, "name": s.get(Student, p.student_id).name, "mark": p.mark,
             "note": p.note, "confirmed": lessons.counted(s, p)} for p in lessons.participants(s, x.id)]
    return out


def enrolment(s, e: Enrolment) -> dict:
    slot = s.get(Slot, e.slot_id)
    course = s.get(Course, slot.course_id)
    term = s.get(Term, e.term_id)
    return {**row(e), "student_name": s.get(Student, e.student_id).name, "course_cs": course.name_cs,
            "course_en": course.name_en, "teacher_name": s.get(Teacher, slot.teacher_id).name,
            "room_name": s.get(Room, slot.room_id).name, "weekday": slot.weekday, "start": slot.start,
            "duration": slot.duration, "term_number": term.number, "term_starts": term.starts,
            "term_ends": term.ends}


def slot(s, x: Slot) -> dict:
    course = s.get(Course, x.course_id)
    held = s.scalars(select(Enrolment).where(Enrolment.slot_id == x.id,
                                             Enrolment.status.in_(("offered", "awaiting", "active"))))
    return {**row(x), "course_cs": course.name_cs, "course_kind": course.kind, "capacity": course.capacity,
            "teacher_name": s.get(Teacher, x.teacher_id).name, "room_name": s.get(Room, x.room_id).name,
            "students": [{"enrolment_id": e.id, "name": s.get(Student, e.student_id).name, "status": e.status,
                          "ends": e.ends} for e in held]}
