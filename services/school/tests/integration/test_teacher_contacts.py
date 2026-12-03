import pytest

from common import testing
from tests.school import School

pytestmark = pytest.mark.integration


def test_a_teacher_gets_the_parents_of_own_students_and_nobody_else_does(client):
    school = School(client)
    student, family = school.student()
    school.post("/enrolments", **school.lesson_request(student))
    url = f"/lessons?first={school.first}&last={school.last}"

    def students(headers):
        return [s for x in client.get(url, headers=headers).json() for s in x["students"]]

    own = students(testing.headers("teacher", teacher_id=school.teacher))
    assert own and all(c["email"] for s in own for c in s["contacts"])
    assert students(testing.headers("teacher", teacher_id=school.teacher_b)) == []
    for other in (
        testing.headers("parent", family_id=family),
        testing.headers("office"),
    ):
        assert all("contacts" not in s for s in students(other))
