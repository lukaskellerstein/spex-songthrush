"""Audit finding 17: the lessons nobody has marked are listed by week."""

from app.models import MonthLock

from .conftest import MONDAY, at, created, refused


def unmarked(town, role="office", user_id=None, **params) -> dict:
    return created(town.get("/unmarked", role=role, user_id=user_id, params=params), 200)


def weeks(answer) -> list[tuple[str, int]]:
    return [(row["week"], row["count"]) for row in answer["weeks"]]


def two_teachers(town):
    """Mondays 15:00 with Petr in the main building, Tuesdays with Jana in the garden."""
    town.enrol(1, weekday=MONDAY)
    town.enrol(2, teacher_id=town.jana, room_id=town.garden_room, weekday=1,
               start="17:00", start_date="2026-09-08")


def test_finding_17_started_lessons_without_a_mark_are_counted_by_week(town):
    two_teachers(town)
    assert unmarked(town) == {"total": 0, "weeks": []}  # nothing has started

    at("2026-09-14", "14:59")
    assert weeks(unmarked(town)) == [("2026-09-07", 2)]
    at("2026-09-14", "15:00")  # a lesson that starts now has started
    answer = unmarked(town)
    assert (answer["total"], weeks(answer)) == (3, [("2026-09-07", 2), ("2026-09-14", 1)])


def test_finding_17_marked_cancelled_excused_and_locked_lessons_are_not_counted(town):
    who = town.enrol(1)
    rows = town.lessons()
    created(town.excuse(who, rows[2]), 200)  # 21 September, by the parent: marked
    at("2026-09-29")
    created(town.mark(town.lesson("2026-09-07")), 200)
    created(town.cancel(town.lesson("2026-09-14")), 200)
    assert unmarked(town) == {"total": 0, "weeks": []}  # and 21 September is excused
    at("2026-10-06")
    assert weeks(unmarked(town)) == [("2026-10-05", 1)]


def test_finding_17_a_locked_month_is_not_counted(town):
    town.enrol(1)
    at("2026-10-06")
    assert [week for week, _ in weeks(unmarked(town))] == [
        "2026-09-07", "2026-09-14", "2026-09-21", "2026-10-05",
    ]
    # A locked month cannot hold unmarked lessons by the API: the lock is written here.
    with town.db.session() as session:
        session.add(MonthLock(month="2026-09"))
    assert weeks(unmarked(town)) == [("2026-10-05", 1)]


def test_finding_17_the_filters_of_the_timetable_apply(town):
    two_teachers(town)
    at("2026-09-09")
    assert unmarked(town)["total"] == 2
    for params in (
        {"teacher_id": town.petr},
        {"room_id": town.plain_room},
        {"building_id": town.main["id"]},
        {"building_id": town.garden["id"]},
        {"teacher_id": town.jana},
    ):
        assert unmarked(town, **params)["total"] == 1, params
    assert unmarked(town, teacher_id=town.petr, building_id=town.garden["id"])["total"] == 0


def test_finding_17_a_teacher_counts_only_their_own_lessons(town):
    two_teachers(town)
    at("2026-09-09")
    assert unmarked(town, "teacher", town.petr)["total"] == 1
    # The filter cannot be used to ask about a colleague.
    assert unmarked(town, "teacher", town.petr, teacher_id=town.jana)["total"] == 1
    refused(town.get("/unmarked", role="parent"), 403, "forbidden")


def test_finding_17_a_teacher_counts_from_the_current_year_the_office_all(town):
    town.enrol(1)
    town.year("2027/28", 2027)
    at("2027-09-02")
    assert unmarked(town)["total"] > 0
    assert unmarked(town, "teacher", town.petr) == {"total": 0, "weeks": []}
