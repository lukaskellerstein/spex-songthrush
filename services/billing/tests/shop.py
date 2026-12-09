"""A priced term and families, delivered to billing the way the school would tell it."""

import uuid
from datetime import timedelta

from app.db.models import FamilyDiscount, shared
from app.events import catalog, copies
from common import clock, testing

DIRECTOR = testing.headers("director")


class Shop:
    def __init__(
        self, client, db, confirm_by=None, number=1, percent=10, covers_rent=False, rule=True
    ) -> None:
        self.client, self.db = client, db
        self.year, self.term = str(uuid.uuid4()), str(uuid.uuid4())
        self.first = clock.today() + timedelta(days=7)
        self.deliver(
            catalog.term_changed,
            "term_changed",
            term_id=self.term,
            school_year_id=self.year,
            year_label="2026/27",
            number=number,
            first_day=str(self.first),
            last_day=str(self.first + timedelta(weeks=20)),
            confirm_by=str(confirm_by) if confirm_by else None,
        )
        if rule:
            self.rule(number, percent, covers_rent)
        details = {
            "name": "Škola",
            "address": "Ulice 1",
            "company_id": "00000000",
            "bank_account": "1/0100",
        }
        assert client.put("/school-details", json=details, headers=DIRECTOR).status_code == 200
        self.piano = self.course("Klavír", 7800)
        self.violin = self.course("Housle", 5400)

    def rule(self, number: int, percent: int, covers_rent: bool = False) -> None:
        """The family discount of the term (the old rule unless a test says otherwise)."""
        with self.db.transaction() as session:
            session.add(
                FamilyDiscount(
                    school_year_id=uuid.UUID(self.year),
                    term_number=number,
                    percent=percent,
                    covers_rent=covers_rent,
                )
            )

    def add_term(self, number: int, percent: int, covers_rent: bool = False) -> str:
        """Another term of the same school year, 150 days after the first, with its rule."""
        term = str(uuid.uuid4())
        first = self.first + timedelta(days=150)
        self.deliver(
            catalog.term_changed,
            "term_changed",
            term_id=term,
            school_year_id=self.year,
            year_label="2026/27",
            number=number,
            first_day=str(first),
            last_day=str(first + timedelta(weeks=20)),
            confirm_by=None,
        )
        self.rule(number, percent, covers_rent)
        return term

    def deliver(self, handler, name: str, /, **data) -> None:
        testing.deliver(self.db, shared, handler, name, data)

    def course(self, name: str, price: int) -> str:
        ident = str(uuid.uuid4())
        self.deliver(
            catalog.course_changed,
            "course_changed",
            course_id=ident,
            kind="individual",
            instrument=None,
            minutes=45,
            name_cs=name,
            name_en=name,
        )
        body = {"school_year_id": self.year, "course_id": ident, "amount": price}
        assert self.client.put("/prices", json=body, headers=DIRECTOR).status_code == 200
        return ident

    def family(self, *born: str) -> tuple[str, list[str]]:
        family = str(uuid.uuid4())
        students = [str(uuid.uuid4()) for _ in born or ("2015-01-01",)]
        self.deliver(
            copies.family_changed,
            "family_changed",
            family_id=family,
            language="cs",
            left_on=None,
            contacts=[{"name": "Rodič", "email": f"{family[:8]}@example.test", "phone": ""}],
            students=[
                {"id": s, "name": f"Dítě {i}", "birth_date": b}
                for i, (s, b) in enumerate(zip(students, born or ("2015-01-01",), strict=True))
            ],
        )
        return family, students

    def enrol(self, family: str, student: str, course: str, n=20, k=20, **change) -> str:
        data = {
            "enrolment_id": str(uuid.uuid4()),
            "student_id": student,
            "family_id": family,
            "course_id": course,
            "term_id": self.term,
            "state": "active",
            "n": n,
            "k": k,
            "starts_on": str(self.first),
            "ends_on": None,
            "any_lesson_taken": False,
        } | change
        self.deliver(copies.enrolment_changed, "enrolment_changed", **data)
        return data["enrolment_id"]

    def run(self, expect: int = 200, term: str | None = None) -> list[str]:
        answer = self.client.post(
            "/invoice-runs", json={"term_id": term or self.term}, headers=testing.headers("office")
        )
        assert answer.status_code == expect, answer.text
        return answer.json().get("numbers", answer.json())

    def invoices(self, family: str | None = None) -> list[dict]:
        headers = testing.headers("office")
        found = self.client.get("/invoices", headers=headers).json()
        found.sort(key=lambda i: i["number"])
        return [i for i in found if family in (None, i["family_id"])]

    def statement(self, *rows: str) -> dict:
        content = "date;amount;currency;variable_symbol;account_name;message\n" + "".join(
            f"{clock.today()};{row}\n" for row in rows
        )
        answer = self.client.post(
            "/statements",
            files={"file": ("vypis.csv", content.encode(), "text/csv")},
            headers=testing.headers("office"),
        )
        assert answer.status_code == 201, answer.text
        return answer.json()
