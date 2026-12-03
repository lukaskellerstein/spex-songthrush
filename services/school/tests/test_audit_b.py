"""School's part of audit findings 16, 21, 22, 23 and 28."""

from sqlalchemy import create_engine, text

from songthrush_common import testing
from songthrush_common.migrations import run_migrations

from .conftest import at, created, refused
from .test_audit_migration import copy_rows, upgrade_to
from .test_lessons import job


def service_get(town, path):
    return town.http.get(path, headers=testing.headers("service"))


def mondays(town, who) -> None:
    """The town's families have Mondays 15:00 from 2026-09-07."""
    assert town.lessons(to="2026-09-07")[0]["date"] == "2026-09-07"


def test_finding_16_the_month_can_be_read_without_locking_it(town):
    town.enrol()
    first = town.lessons(to="2026-09-07")[0]
    refused(service_get(town, "/internal/months/2026-09"), 409, "month_not_ended")
    at("2026-10-02")
    unmarked = service_get(town, "/internal/months/2026-09")
    assert (unmarked.status_code, unmarked.json()["code"]) == (409, "month_unmarked")
    refused(service_get(town, "/internal/months/2026-13"), 422, "invalid_request")
    for lesson in town.lessons(to="2026-09-30"):
        created(town.mark(lesson), 200)
    read = created(service_get(town, "/internal/months/2026-09"), 200)
    assert read["lessons"][0]["lesson_id"] == first["id"]
    # Nothing is locked: the marks can still be changed.
    created(town.mark(first, "not_excused"), 200)
    closed = town.http.post("/internal/months/2026-09/close", headers=testing.headers("service"))
    assert created(closed, 200)["lessons"] == read["lessons"]
    refused(town.mark(first), 409, "month_closed")
    assert created(service_get(town, "/internal/months/2026-09"), 200) == closed.json()
    assert town.call("office", "GET", "/internal/months/2026-09").status_code == 403


def test_finding_21_every_term_is_published_once_also_without_enrolments(town):
    events = town.events("school.term_changed")
    assert [(e["term_id"], e["number"], e["version"]) for e in events] == [
        (town.term1["id"], 1, 1),
        (town.term2["id"], 2, 1),
    ]
    assert events[1] == {
        "term_id": town.term2["id"],
        "year_name": "2026/27",
        "number": 2,
        "start": town.term2["start"],
        "end": town.term2["end"],
        "version": 1,
    }
    job(town, "sync-lessons")
    assert len(town.events("school.term_changed")) == 2
    year = created(town.get("/years"), 200)[0]
    body = {
        "name": "2026/27",
        "terms": [{"start": t["start"], "end": t["end"]} for t in year["terms"]],
    }
    body["terms"][1]["end"] = "2027-06-25"
    created(town.put(f"/years/{town.year_id}", body), 200)
    changed = town.events("school.term_changed")[2:]
    assert [(e["term_id"], e["end"], e["version"]) for e in changed] == [
        (town.term2["id"], "2027-06-25", 2)
    ]
    # Terms from before the event are published by the job.
    with town.db.engine.begin() as connection:
        connection.execute(text("UPDATE terms SET published = NULL, event_version = 0"))
    job(town, "sync-lessons")
    assert len(town.events("school.term_changed")) == 5


def test_finding_22_the_money_back_names_its_enrolment(town):
    town.prices()
    who = town.enrol()
    created(town.cancel(town.lessons(to="2026-09-07")[0]), 200)
    at("2027-02-01")
    job(town, "refunds-due")
    assert [e["enrolment_id"] for e in town.events("school.refund_due")] == [who["enrolment"]]


def test_finding_23_marking_a_family_left_ends_its_enrolments_on_that_day(town):
    mondays(town, town.enrol(1))
    late = town.enrol(2, start="16:00")
    early = town.enrol(3, start="17:00")
    assert town.events("school.enrolment_changed")[-1]["lessons_billable"] > 3
    at("2026-09-14", "15:30")  # the 15:00 lesson of today has started, the 16:00 one not
    first = next(
        e for e in town.events("school.enrolment_changed") if e["lessons_billable"]
    )
    created(town.post(f"/families/{first['family_id']}/left"), 200)
    created(town.post(f"/families/{late['family']}/left"), 200)

    def last(enrolment):
        return [
            e for e in town.events("school.enrolment_changed")
            if e["enrolment_id"] == enrolment
        ][-1]

    started = last(first["enrolment_id"])
    assert (started["status"], started["end_date"], started["lessons_billable"]) == (
        "ended", "2026-09-15", 2,
    )
    waiting = last(late["enrolment"])
    assert (waiting["end_date"], waiting["lessons_billable"]) == ("2026-09-14", 1)
    # An earlier end date stays.
    created(town.post(f"/enrolments/{early['enrolment']}/end", {"from": "2026-09-21"}), 200)
    with town.db.engine.begin() as connection:
        connection.execute(
            text("UPDATE enrolments SET end_date = '2026-09-10' WHERE id = :id"),
            {"id": early["enrolment"]},
        )
    created(town.post(f"/families/{early['family']}/left"), 200)
    assert last(early["enrolment"])["end_date"] == "2026-09-10"


def test_finding_23_the_upgrade_dates_the_enrolments_of_families_that_left(town):
    left, stayed = town.enrol(1), town.enrol(2, start="16:00")
    ended = town.enrol(3, start="17:00")  # by the office, before the upgrade
    at("2026-09-09", "23:30")  # 21:30 UTC, the same day in Prague
    created(town.post(f"/families/{left['family']}/left"), 200)
    with town.db.engine.begin() as connection:
        connection.execute(text("UPDATE enrolments SET end_date = NULL"))
        connection.execute(
            text("UPDATE enrolments SET status = 'ended', end_date = '2026-09-08' WHERE id = :id"),
            {"id": ended["enrolment"]},
        )

    url = testing.fresh_database("school_upgrade_b_test")
    upgrade_to(url, "0007")
    copy_rows(town.db.engine, url)
    run_migrations(url, "migrations")

    engine = create_engine(url)
    with engine.connect() as connection:
        ends = dict(
            connection.execute(text("SELECT id::text, end_date::text FROM enrolments")).all()
        )
        assert ends == {
            left["enrolment"]: "2026-09-09",
            stayed["enrolment"]: None,
            ended["enrolment"]: "2026-09-08",
        }
        # The ended ones are said again by the next sync-lessons.
        unsaid = dict(
            connection.execute(
                text("SELECT id::text, published IS NULL FROM enrolments")
            ).all()
        )
        assert unsaid == {
            left["enrolment"]: True,
            stayed["enrolment"]: False,
            ended["enrolment"]: True,
        }
        versions = connection.execute(text("SELECT event_version, published FROM terms")).all()
        assert [tuple(row) for row in versions] == [(0, None), (0, None)]
    engine.dispose()


def test_finding_28_the_enrolment_event_names_the_instrument(town):
    town.enrol(1)
    town.member(2, town.group())
    events = {e["kind"]: e for e in town.events("school.enrolment_changed")}
    assert events["individual"]["instrument"] == "violin"
    assert "instrument" not in events["group"]
