"""Who an announcement goes to (request songthrush.school.audience)."""

import uuid
from typing import Any

from sqlalchemy import func, select

from app.db.models import Enrolment, Family, Group, Student
from common.db import Database


def replier(db: Database):
    def audience(data: dict[str, Any]) -> dict[str, Any]:
        query = select(Student.family_id).join(Family, Family.id == Student.family_id)
        if data["audience"] == "school":
            query = select(Family.id).where(Family.left_on.is_(None))
        else:
            column: Any = Enrolment.course_id
            if data["audience"] == "teacher":
                # A group's teacher is the group's.
                column = func.coalesce(Group.teacher_id, Enrolment.teacher_id)
            joined = query.join(Enrolment, Enrolment.student_id == Student.id)
            query = joined.outerjoin(Group, Group.id == Enrolment.group_id).where(
                column == uuid.UUID(data["id"]),
                Enrolment.state.in_(("active", "awaiting_confirmation")),
            )
        with db.transaction() as session:
            return {"family_ids": sorted({str(i) for i in session.scalars(query)})}

    return audience
