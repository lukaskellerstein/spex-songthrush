"""The director's numbers about teaching."""
from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from .joining import waiting_list
from .models import Building, Enrolment, GroupCourse, Lesson, Room, Slot, Teacher, Term


def _key(thing) -> tuple:
    return (thing.instrument or "", thing.group_course_id or "")


def overview(db: Session, term: Term) -> dict:
    groups = {g.id: g for g in db.scalars(select(GroupCourse))}

    def course(key: tuple) -> dict:
        instrument, group_id = key
        group = groups.get(group_id)
        return {"instrument": instrument or None,
                "group": {"cs": group.name_cs, "en": group.name_en} if group else None}

    students: dict[tuple, set] = defaultdict(set)
    for e in db.scalars(select(Enrolment).where(Enrolment.term_id == term.id)):
        if e.end_date is None or e.end_date >= e.start_date:
            students[_key(e.slot)].add(e.child_id)
    waiting: dict[tuple, int] = defaultdict(int)
    for app in waiting_list(db):
        waiting[_key(app)] += 1

    booked: dict[str, int] = defaultdict(int)
    for slot in db.scalars(select(Slot).where(Slot.term_id == term.id, Slot.end_date.is_(None))):
        booked[slot.room_id] += slot.duration
    rooms = []
    for room in db.scalars(select(Room).join(Building, Room.building_id == Building.id)
                           .order_by(Building.name, Room.name)):
        open_minutes = sum(b - a for a, b in room.building.hours.values())
        rooms.append({"room": room.name, "building": room.building.name, "booked_minutes": booked[room.id],
                      "open_minutes": open_minutes,
                      "percent": round(100 * booked[room.id] / open_minutes) if open_minutes else 0})

    teachers = {t.id: t.name for t in db.scalars(select(Teacher))}
    hours: dict[tuple, int] = defaultdict(int)
    outcomes: dict[tuple, dict] = defaultdict(lambda: dict(attended=0, excused=0, not_excused=0, cancelled=0,
                                                           held=0))
    for item in db.scalars(select(Lesson).where(Lesson.term_id == term.id, Lesson.kind != "trial")):
        row = outcomes[_key(item)]
        if item.cancelled_by:
            row["cancelled"] += 1
        elif item.marked_at:
            row["held"] += 1
            hours[(item.teacher_id, item.date.strftime("%Y-%m"))] += item.duration
            for a in item.attendances:
                row[a.mark] += 1

    keys = sorted(set(students) | set(waiting), key=str)
    return {
        "students": [{**course(k), "students": len(students.get(k, ())), "waiting": waiting.get(k, 0)}
                     for k in keys],
        "rooms": rooms,
        "teacher_hours": [{"teacher": teachers[t], "month": m, "hours": round(v / 60, 2)}
                          for (t, m), v in sorted(hours.items(), key=lambda x: (x[0][1], teachers[x[0][0]]))],
        "courses": [{**course(k), **v} for k, v in sorted(outcomes.items(), key=str)],
    }
