"""Rates, closing a month through school, the frozen figures and the file."""

import threading

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from songthrush_common import auth
from songthrush_common.client import ServiceClient

from .conftest import ok, refused, uid


class School:
    """School's month endpoints, faked at the transport."""

    def __init__(self, office) -> None:
        self.office = office
        self.lessons: list[dict] = []
        self.answer = None  # instead of the lessons: a response, or an exception
        self.calls: list[str] = []
        self.on_call = None
        office.app.state.school = ServiceClient(
            "http://school:8000",
            office.app.state.settings,
            transport=httpx.MockTransport(self.handle),
        )

    def handle(self, request: httpx.Request) -> httpx.Response:
        secret = self.office.app.state.settings.internal_token_secret
        claims = auth.verify_token(secret, request.headers[auth.TOKEN_HEADER])
        assert claims["role"] == "service"
        locks = request.url.path.endswith("/close")
        assert request.method == ("POST" if locks else "GET")
        self.calls.append(request.url.path)
        if self.on_call:
            self.on_call()
        if isinstance(self.answer, Exception):
            raise self.answer
        if self.answer is not None:
            return self.answer
        month = request.url.path.split("/")[3]
        return httpx.Response(200, json={"month": month, "lessons": self.lessons})

    def lesson(self, teacher: str, name: str, day: str, kind: str, minutes: int, status="held"):
        self.lessons.append(
            {
                "lesson_id": uid(600_000 + len(self.lessons)),
                "date": day,
                "teacher_id": teacher,
                "teacher_name": name,
                "kind": kind,
                "minutes": minutes,
                "status": status,
            }
        )


@pytest.fixture
def school(office):
    return School(office)


def close(office, month="2026-07", role="office"):
    return office.call(role, "POST", f"/months/{month}/close")


def october(office, school):
    """Two teachers; Jana's rate changes in the middle of the month."""
    jana = office.teacher(1, "Jana Dvořáková")
    petr = office.teacher(2, "=Petr")
    ok(office.rate(jana, "2026-01-01", 401, 600))
    ok(office.rate(jana, "2026-10-15", 500, 700))
    ok(office.rate(petr, "2026-10-01", 333, 0))
    for day, kind, minutes in (
        ("2026-10-05", "individual", 45),  # 45 x 401 = 18045
        ("2026-10-12", "group", 60),  # 60 x 600 = 36000
        ("2026-10-19", "individual", 45),  # 45 x 500 = 22500
        ("2026-10-20", "group", 45),  # 45 x 700 = 31500
        ("2026-10-26", "individual", 30),  # 30 x 500 = 15000
    ):
        school.lesson(jana, "Jana Dvořáková", day, kind, minutes)
    school.lesson(jana, "Jana Dvořáková", "2026-10-27", "individual", 60, status="cancelled")
    school.lesson(petr, "=Petr", "2026-10-06", "individual", 30)  # 9990 / 60 = 166.5
    return jana, petr


def figures(month):
    return [
        (r["teacher_name"], r["individual_minutes"], r["group_minutes"], r["pay"])
        for r in month["rows"]
    ]


# 123045 / 60 = 2050.75
OCTOBER = [("=Petr", 30, 0, 166), ("Jana Dvořáková", 120, 105, 2050)]


# --- rates -------------------------------------------------------------------------------


def test_only_the_director_sets_rates_and_both_read_them(office):
    jana = office.teacher(1, "Jana")
    office.teacher(2, "Office person", role="office")
    refused(office.rate(jana, "2026-09-01", 400, 600, role="office"), 403, "forbidden")
    refused(office.rate(uid(1), "2026-09-01", 400, 600), 404, "teacher_not_found")
    refused(office.rate(jana, "2026-09-01", -1, 600), 422, "invalid_request")
    ok(office.rate(jana, "2026-09-01", 400, 600))
    ok(office.rate(jana, "2027-02-01", 450, 650))
    row = ok(office.rate(jana, "2026-09-01", 0, 610))  # the same date replaces
    assert row["rates"] == [
        {"valid_from": "2026-09-01", "individual": 0, "group": 610},
        {"valid_from": "2027-02-01", "individual": 450, "group": 650},
    ]
    for role in ("office", "director"):
        assert ok(office.get("/teacher-rates", role=role)) == [row]


def test_teachers_names_follow_identity(office):
    jana = office.teacher(1, "Jana")
    office.teacher(1, "Jana Nová", active=False)
    office.event(
        "identity.account_changed",
        {"account_id": jana, "email": "x", "name": "Old", "role": "teacher", "active": True,
         "version": 1},
    )
    (row,) = ok(office.get("/teacher-rates"))
    assert (row["name"], row["active"], row["rates"]) == ("Jana Nová", False, [])


# --- closing -----------------------------------------------------------------------------


def test_closing_freezes_hours_and_pay(office, school):
    jana, _ = october(office, school)
    assert ok(office.get("/months")) == []
    closed = ok(close(office, "2026-10"))
    assert school.calls == ["/internal/months/2026-10", "/internal/months/2026-10/close"]
    assert (closed["month"], closed["closed_on"], figures(closed)) == (
        "2026-10",
        "2026-08-18",
        OCTOBER,
    )
    # Later rates and a different answer change nothing; school is not even asked.
    ok(office.rate(jana, "2026-01-01", 9000, 9000))
    school.lessons.clear()
    assert ok(close(office, "2026-10", role="director")) == closed
    assert len(school.calls) == 2
    assert ok(office.get("/months")) == [closed]


def test_the_file_for_the_accountant(office, school):
    october(office, school)
    refused(office.get("/months/2026-10/pay.csv"), 404, "month_not_closed")
    ok(close(office, "2026-10"))
    response = office.get("/months/2026-10/pay.csv")
    assert response.status_code == 200
    assert response.headers["content-type"] == "text/csv; charset=utf-8"
    assert response.headers["content-disposition"] == 'attachment; filename="pay-2026-10.csv"'
    assert response.content.startswith(b"\xef\xbb\xbf")
    assert response.content.decode("utf-8-sig").splitlines() == [
        "měsíc;učitel;individuální hodiny;skupinové hodiny;hodiny celkem;odměna Kč",
        "2026-10;'=Petr;0,50;0,00;0,50;166",
        "2026-10;Jana Dvořáková;2,00;1,75;3,75;2050",
    ]


def test_a_missing_rate_stores_nothing_and_closing_again_works(office, school):
    jana = office.teacher(1, "Jana")
    ok(office.rate(jana, "2026-07-10", 400, 600))
    school.lesson(jana, "Jana", "2026-07-06", "individual", 60)
    school.lesson(uid(77), "Neznámý", "2026-07-07", "group", 60)
    params = refused(close(office), 409, "rate_not_set")
    assert params == {
        "teachers": [
            {"teacher_id": jana, "teacher_name": "Jana"},
            {"teacher_id": uid(77), "teacher_name": "Neznámý"},
        ]
    }
    assert ok(office.get("/months")) == []
    school.lessons.pop()
    ok(office.rate(jana, "2026-07-01", 300, 600))
    assert figures(ok(close(office))) == [("Jana", 60, 0, 300)]


def test_finding_16_with_a_rate_missing_school_is_not_asked_to_lock(office, school):
    school.lesson(uid(77), "Neznámý", "2026-07-07", "group", 60)
    refused(close(office), 409, "rate_not_set")
    assert school.calls == ["/internal/months/2026-07"]


@pytest.mark.parametrize(
    ("code", "params"),
    [
        ("month_unmarked", {"lessons": [{"date": "2026-07-06", "teacher_name": "Jana"}]}),
        ("month_not_ended", {}),
    ],
)
def test_schools_refusal_is_passed_on_and_nothing_is_stored(office, school, code, params):
    school.answer = httpx.Response(409, json={"code": code, "message": "x", "params": params})
    assert refused(close(office), 409, code) == params
    assert ok(office.get("/months")) == []


@pytest.mark.parametrize(
    "answer",
    [
        httpx.ConnectError("no school"),
        httpx.ReadTimeout("slow"),
        httpx.Response(500, json={"code": "internal_error", "params": {}}),
        httpx.Response(403, json={"code": "forbidden", "params": {}}),
    ],
)
def test_school_out_of_reach(office, school, answer):
    school.answer = answer
    refused(close(office), 503, "service_unavailable")
    assert ok(office.get("/months")) == []


@pytest.mark.parametrize("month", ["2026-13", "2026-7", "july"])
def test_a_month_is_year_and_month(office, school, month):
    refused(close(office, month), 422, "invalid_request")
    assert school.calls == []


def test_a_month_with_nothing_held_closes_empty(office, school):
    assert ok(close(office))["rows"] == []


def test_no_lock_is_held_while_school_is_asked(office, school):
    def lock_is_free():
        with office.db.engine.begin() as connection:
            assert connection.scalar(
                text("SELECT pg_try_advisory_xact_lock(hashtextextended('billing:money', 0))")
            )

    school.on_call = lock_is_free
    ok(close(office))
    assert len(school.calls) == 2


def test_closing_twice_at_once_makes_one_record(office, school):
    october(office, school)
    both = threading.Barrier(2, timeout=20)
    school.on_call = both.wait  # both have found it open and asked school
    answers = []
    threads = [
        threading.Thread(target=lambda: answers.append(close(office, "2026-10"))) for _ in range(2)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    assert [a.status_code for a in answers] == [200, 200], [a.text for a in answers]
    assert answers[0].json() == answers[1].json()
    assert figures(answers[0].json()) == OCTOBER
    assert len(ok(office.get("/months"))) == 1


def test_a_closed_month_cannot_be_changed_in_the_database_either(office, school):
    october(office, school)
    ok(close(office, "2026-10"))
    for statement in (
        "UPDATE pay_rows SET pay = 0",
        "DELETE FROM pay_rows",
        "DELETE FROM closed_months",
    ):
        with pytest.raises(DBAPIError, match="never updated or deleted"):
            with office.db.session() as session:
                session.execute(text(statement))
