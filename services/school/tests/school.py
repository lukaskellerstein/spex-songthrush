"""A small made-up school, set up through the API."""

import uuid
from datetime import date, timedelta

from common import clock, testing

OFFICE = testing.headers("office")


def monday(offset_weeks: int = 0) -> date:
    today = clock.today()
    return today - timedelta(days=today.weekday()) + timedelta(weeks=offset_weeks)


class School:
    def __init__(self, client, first: date | None = None, weeks: int = 10) -> None:
        self.client = client
        self.first = first or monday(1)
        self.last = self.first + timedelta(weeks=weeks) - timedelta(days=1)
        self.year = self.post("/years", label="2026/27")["id"]
        self.term = self.post(
            "/terms",
            school_year_id=self.year,
            number=1,
            first_day=str(self.first),
            last_day=str(self.last),
        )["id"]
        self.main = self.post("/buildings", name="Hlavní")["id"]
        self.garden = self.post("/buildings", name="Zahradní")["id"]
        for building in (self.main, self.garden):
            for weekday in range(7):
                self.post(
                    "/opening-hours",
                    building_id=building,
                    weekday=weekday,
                    opens="08:00",
                    closes="20:00",
                )
        self.piano_room = self.room(self.main, "Klavírní", has_piano=True)
        self.other_piano = self.room(self.main, "Malá", has_piano=True)
        self.garden_room = self.room(self.garden, "Zahrada", has_piano=True)
        self.course = self.post(
            "/courses",
            kind="individual",
            instrument="piano",
            minutes=45,
            name_cs="Klavír 45",
            name_en="Piano 45",
        )["id"]
        self.group_course = self.post(
            "/courses", kind="group", minutes=60, name_cs="Přípravka", name_en="Beginners"
        )["id"]
        self.teacher = self.new_teacher("Učitelka A")
        self.teacher_b = self.new_teacher("Učitel B")

    def post(self, path: str, expect: int | None = None, **body):
        answer = self.client.post(path, json=body, headers=OFFICE)
        assert answer.status_code == (expect or answer.status_code) and (
            expect or answer.status_code < 300
        ), (path, answer.status_code, answer.text)
        return answer.json()

    def room(self, building: str, name: str, **flags) -> str:
        return self.post("/rooms", building_id=building, name=name, capacity=8, **flags)["id"]

    def new_teacher(self, name: str) -> str:
        teacher = self.post("/teachers", name=name, email=f"{uuid.uuid4().hex[:8]}@example.test")
        for building in (self.main, self.garden):
            for weekday in range(7):
                self.post(
                    "/availability",
                    teacher_id=teacher["id"],
                    building_id=building,
                    weekday=weekday,
                    starts="08:00",
                    ends="20:00",
                )
        return teacher["id"]

    def student(self, born: str = "2018-05-05") -> tuple[str, str]:
        """Returns (student id, family id)."""
        mail = f"{uuid.uuid4().hex[:8]}@example.test"
        family = self.post("/families", contacts=[{"name": "Rodič", "email": mail}])
        student = self.post("/students", family_id=family["id"], name="Dítě", birth_date=born)
        return student["id"], family["id"]

    def lesson_request(self, student: str, start: str = "15:00", **change) -> dict:
        return {
            "student_id": student,
            "course_id": self.course,
            "term_id": self.term,
            "teacher_id": self.teacher,
            "room_id": self.piano_room,
            "weekday": 0,
            "start": start,
        } | change

    def group(self, **change) -> dict:
        body = {
            "course_id": self.group_course,
            "term_id": self.term,
            "teacher_id": self.teacher_b,
            "room_id": self.other_piano,
            "weekday": 2,
            "start": "16:00",
            "size_limit": 2,
            "min_age": 5,
            "max_age": 10,
        } | change
        return self.post("/groups", **body)

    def lessons(self, headers=OFFICE) -> list[dict]:
        answer = self.client.get(
            f"/lessons?first={self.first}&last={self.last}", headers=headers
        )
        assert answer.status_code == 200, answer.text
        return answer.json()
