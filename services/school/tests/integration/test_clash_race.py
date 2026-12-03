"""Two people book the same room or teacher at the same moment: only one succeeds."""

import threading

import pytest
from sqlalchemy import func, select

from app.db.models import Lesson
from common import testing
from tests.school import School

pytestmark = pytest.mark.integration


@pytest.mark.parametrize("shared_thing", ["room", "teacher"])
def test_only_one_of_two_simultaneous_bookings_succeeds(client, db, shared_thing):
    school = School(client)
    for hour in range(9, 15):
        change = (
            {"teacher_id": school.teacher_b}
            if shared_thing == "room"
            else {"room_id": school.other_piano}
        )
        start = f"{hour:02d}:00"
        bodies = [
            school.lesson_request(school.student()[0], start),
            school.lesson_request(school.student()[0], start, **change),
        ]
        barrier, answers = threading.Barrier(2), []

        def book(body, barrier=barrier, answers=answers):
            barrier.wait()
            answers.append(client.post("/enrolments", json=body, headers=testing.headers("office")))

        threads = [threading.Thread(target=book, args=(b,)) for b in bodies]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert sorted(a.status_code for a in answers) == [201, 409]
        assert answers[0].json().get("code", answers[1].json().get("code")).endswith("_busy")
    with db.transaction() as session:
        assert session.scalar(select(func.count()).select_from(Lesson)) == 6 * 10
