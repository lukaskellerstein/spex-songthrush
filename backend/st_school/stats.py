"""The director's numbers that the school knows."""
from sqlalchemy import func, select

from . import scheduling
from .models import (Application, Building, Course, Enrolment, Lesson, OpeningHours, Participant, Room, Slot, Term)


def term_numbers(s, term: Term) -> dict:
    courses = []
    for c in s.scalars(select(Course).order_by(Course.kind, Course.name_cs)):
        students = s.scalar(select(func.count(func.distinct(Enrolment.student_id))).join(Slot)
                            .where(Slot.course_id == c.id, Enrolment.term_id == term.id,
                                   Enrolment.status.in_(("active", "ended"))))
        waiting = s.scalar(select(func.count()).select_from(Application)
                           .where(Application.course_id == c.id, Application.status == "waiting"))
        counts = dict(attended=0, excused=0, not_excused=0, cancelled=0)
        rows = s.execute(select(Lesson, Participant).join(Participant, Participant.lesson_id == Lesson.id)
                         .where(Lesson.course_id == c.id, Lesson.term_id == term.id, Lesson.kind != "trial",
                                Lesson.state != "removed"))
        seen = {}
        for lesson, p in rows:
            # A group lesson is one lesson: it took place if anybody attended.
            if lesson.state == "cancelled":
                if lesson.cancelled_by != "family":
                    seen[lesson.id] = "cancelled"
            elif p.mark:
                key = lesson.id if c.kind == "group" else p.id
                if seen.get(key) != "attended":
                    seen[key] = p.mark
        for value in seen.values():
            counts["cancelled" if value == "teacher_cancelled" else value] += 1
        courses.append({"id": c.id, "name": c.name_cs, "instrument": c.instrument, "kind": c.kind,
                        "students": students, "waiting": waiting, **counts})
    rooms = []
    for r in s.scalars(select(Room).order_by(Room.building_id, Room.name)):
        open_minutes = sum(scheduling.minutes(h.closes) - scheduling.minutes(h.opens) for h in s.scalars(
            select(OpeningHours).where(OpeningHours.building_id == r.building_id)))
        used = s.scalar(select(func.coalesce(func.sum(Slot.duration), 0))
                        .where(Slot.room_id == r.id, Slot.term_id == term.id, Slot.active.is_(True)))
        rooms.append({"id": r.id, "name": r.name, "building": s.get(Building, r.building_id).name,
                      "booked_minutes": used, "open_minutes": open_minutes,
                      "percent": round(100 * used / open_minutes) if open_minutes else 0})
    return {"courses": courses, "rooms": rooms}
