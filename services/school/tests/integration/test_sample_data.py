from datetime import date

import pytest
from sqlalchemy import func, select

from app.cli import sample_data
from app.db.models import ClosedDay, Enrolment, Lesson, Room, Student, Teacher, shared
from common import testing

pytestmark = pytest.mark.integration


def test_sample_school_is_valid_and_sends_nothing(db):
    with db.transaction() as session:
        counts = sample_data.load(session)
    assert (counts["rooms"], counts["teachers"], counts["families"]) == (11, 22, 40)
    with db.transaction() as session:
        count = lambda model: session.scalar(select(func.count()).select_from(model))  # noqa: E731
        assert (count(Room), count(Teacher)) == (11, 22)
        individuals = counts["individual_enrolments"]
        assert individuals >= count(Student) * 0.7
        assert count(Enrolment) == individuals + counts["group_places"]
        assert count(Lesson) > 500
        # The two July holidays, so that a summer course is warned about them.
        july = select(ClosedDay.day).where(ClosedDay.day.in_([date(2027, 7, 5), date(2027, 7, 6)]))
        assert len(session.scalars(july).all()) == 2
        names = set(session.scalars(select(shared.outbox.c.name)))
    assert names == {
        "term_changed",
        "course_changed",
        "teacher_changed",
        "family_changed",
        "enrolment_changed",
    }
    assert testing.published(db, shared)
