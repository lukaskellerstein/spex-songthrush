"""Tell the other services about every changed lesson, whichever code changed it.

Teachers' pay and the director's numbers are built from these events.
"""

from itertools import chain
from typing import Any

from sqlalchemy import event, select
from sqlalchemy.orm import Session

from common.events import publish
from school.models import Course, Lesson, LessonStudent, Place, Room

KEY = "changed_lessons"


@event.listens_for(Session, "after_flush")
def remember(session: Session, flush_context: Any) -> None:
    for item in chain(session.new, session.dirty, session.deleted):
        if isinstance(item, Lesson):
            session.info.setdefault(KEY, set()).add(item.id)
        elif isinstance(item, LessonStudent):
            session.info.setdefault(KEY, set()).add(item.lesson_id)
        elif isinstance(item, Place):
            # Accepting a held place makes its lessons real.
            ids = session.connection().execute(
                select(LessonStudent.lesson_id).where(LessonStudent.place_id == item.id)
            )
            session.info.setdefault(KEY, set()).update(ids.scalars())


def snapshot(session: Session, lesson_id: str) -> tuple[str, dict[str, Any]]:
    lesson = session.get(Lesson, lesson_id)
    if lesson is not None:
        entries = session.execute(
            select(LessonStudent.mark, Place.status)
            .outerjoin(Place, Place.id == LessonStudent.place_id)
            .where(LessonStudent.lesson_id == lesson_id)
        ).all()
        real = [mark for mark, status in entries if status != "held"]
        # A time nobody is on (a free make-up time, a reservation) is not a lesson yet.
        if real:
            course = session.get_one(Course, lesson.course_id)
            return "lesson.saved", {
                "id": lesson.id,
                "term_id": lesson.term_id,
                "course_id": course.id,
                "course_cs": course.name_cs,
                "course_kind": course.kind,
                "teacher_id": lesson.teacher_id,
                "room_id": lesson.room_id,
                "building_id": session.get_one(Room, lesson.room_id).building_id,
                "date": str(lesson.date),
                "start": lesson.start,
                "minutes": lesson.minutes,
                "kind": lesson.kind,
                "status": lesson.status,
                "marks": real,
            }
    return "lesson.removed", {"id": lesson_id}


@event.listens_for(Session, "before_commit")
def send(session: Session) -> None:
    session.flush()
    for lesson_id in sorted(session.info.pop(KEY, ())):
        type_, payload = snapshot(session, lesson_id)
        publish(session, type_, payload)
