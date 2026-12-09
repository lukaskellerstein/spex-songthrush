"""Answers songthrush.school.freeze_month: lock a month and say what was taught (R7)."""

from datetime import date, timedelta
from typing import Any

from sqlalchemy import select, text

from app.db.models import Lesson, MonthLock, Participant, SummerSession, Teacher
from app.domain import journal
from app.domain.locks import COUNTED
from common import clock
from common.db import Database


def freezer(db: Database):
    """Asking again returns the same."""

    def freeze_month(data: dict[str, Any]) -> dict[str, Any]:
        month = data["month"]
        first = date.fromisoformat(f"{month}-01")
        following = (first + timedelta(days=32)).replace(day=1)
        with db.transaction() as session:
            # Waits for writes under way and holds new ones back until the lock is stored.
            session.execute(text("SELECT pg_advisory_xact_lock(hashtext('month-lock'))"))
            known = session.get(MonthLock, month)
            if known:
                return {"lessons": known.lessons}
            if following > clock.today():
                return {"not_over": True}
            rows = session.execute(
                select(Lesson, Participant.mark, Teacher.name)
                .join(Participant, Participant.lesson_id == Lesson.id)
                .join(Teacher, Teacher.id == Lesson.teacher_id)
                .where(Lesson.day >= first, Lesson.day < following, Lesson.state == "planned")
                .order_by(Lesson.starts_at, Lesson.id)
            ).all()
            unmarked, counted = {}, {}
            for lesson, mark, teacher in rows:
                if mark is None:
                    unmarked[lesson.id] = {
                        "teacher": teacher,
                        "day": lesson.day.isoformat(),
                        "start": lesson.start.strftime("%H:%M"),
                    }
                elif mark in COUNTED:
                    counted[lesson.id] = {
                        "lesson_id": str(lesson.id),
                        "teacher_id": str(lesson.teacher_id),
                        "kind": "group" if lesson.group_id else "individual",
                        "minutes": lesson.minutes,
                        "day": lesson.day.isoformat(),
                    }
            if unmarked:
                return {"unmarked": list(unmarked.values())}
            lessons = list(counted.values())
            # Summer mornings have no marks: those still in the timetable were taught.
            mornings = select(SummerSession).where(
                SummerSession.day >= first, SummerSession.day < following
            )
            lessons += [
                {
                    "lesson_id": str(x.id),
                    "teacher_id": str(x.teacher_id),
                    "kind": "group",
                    "minutes": x.minutes,
                    "day": x.day.isoformat(),
                }
                for x in session.scalars(mornings.order_by(SummerSession.day, SummerSession.id))
            ]
            lock = MonthLock(month=month, locked_at=clock.now(), lessons=lessons)
            session.add(lock)
            journal.month(session, lock)
            return {"lessons": lessons}

    return freeze_month
