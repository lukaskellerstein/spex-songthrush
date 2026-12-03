"""Prices per school year: the director sets and copies them."""

import uuid

from sqlalchemy import func, select

from app.models import Course, Price
from .conftest import refused


def prices_body(school, thirty=5400, forty_five=7800, sixty=10200, group=2900):
    return {
        "individual": {"30": thirty, "45": forty_five, "60": sixty},
        "groups": {c["id"]: group for c in school.courses("group")},
    }


def not_set(school):
    return prices_body(school, None, None, None, None)


def test_every_individual_course_carries_the_price_of_its_length(school, db):
    year = school.year()
    path = f"/years/{year['id']}/prices"
    assert school.get(path).json() == not_set(school)
    body = prices_body(school)
    saved = school.put(path, body, role="director")
    assert saved.status_code == 200
    assert saved.json() == body
    assert school.get(path).json() == body  # the office sees them
    with db.session() as session:
        rows = session.execute(
            select(Course.minutes, Price.amount, func.count())
            .join(Price, Price.course_id == Course.id)
            .where(Course.kind == "individual")
            .group_by(Course.minutes, Price.amount)
            .order_by(Course.minutes)
        ).all()
    assert [tuple(r) for r in rows] == [(30, 5400, 7), (45, 7800, 7), (60, 10200, 7)]


def test_saving_replaces_all_and_unset_stays_unset(school):
    year = school.year()
    path = f"/years/{year['id']}/prices"
    school.put(path, prices_body(school), role="director")
    first_group = school.courses("group")[0]["id"]
    saved = school.put(
        path, {"individual": {"45": 8000}, "groups": {first_group: 3000}}, role="director"
    ).json()
    assert saved["individual"] == {"30": None, "45": 8000, "60": None}
    assert saved["groups"][first_group] == 3000
    assert [v for v in saved["groups"].values() if v is not None] == [3000]


def test_only_the_director_changes_prices(school):
    year = school.year()
    path = f"/years/{year['id']}/prices"
    for role in ("office", "teacher", "parent"):
        refused(school.put(path, prices_body(school), role=role), 403, "forbidden")
        refused(school.post(f"{path}/copy", role=role), 403, "forbidden")
    for role in ("teacher", "parent"):
        refused(school.get(path, role=role), 403, "forbidden")
    assert school.get(path).json() == not_set(school)


def test_bad_prices(school):
    year = school.year()
    path = f"/years/{year['id']}/prices"
    body = prices_body(school)
    for bad in (0, -1, 12.5, "5400"):
        for wrong in (
            {**body, "individual": {"30": bad}},
            {**body, "groups": {school.courses("group")[0]["id"]: bad}},
        ):
            refused(school.put(path, wrong, role="director"), 422, "invalid_request")
    refused(
        school.put(path, {**body, "individual": {"90": 100}}, role="director"),
        422,
        "invalid_request",
    )
    for course in (school.courses("individual")[0]["id"], str(uuid.uuid4())):
        refused(
            school.put(path, {**body, "groups": {course: 100}}, role="director"),
            404,
            "course_not_found",
        )
    unknown = f"/years/{uuid.uuid4()}/prices"
    refused(school.put(unknown, body, role="director"), 404, "year_not_found")
    refused(school.get(unknown), 404, "year_not_found")
    refused(school.post(f"{unknown}/copy", role="director"), 404, "year_not_found")
    assert school.get(path).json() == not_set(school)


def test_copy_takes_the_latest_earlier_priced_year(school):
    oldest = school.year("2024/25", 2024)
    priced = school.year("2025/26", 2025)
    school.year("2026/27", 2026)  # earlier but without prices
    target = school.year("2027/28", 2027)
    later = school.year("2028/29", 2028)
    for year, amount in ((oldest, 100), (priced, 200), (later, 900)):
        school.put(
            f"/years/{year['id']}/prices", prices_body(school, amount), role="director"
        )
    path = f"/years/{target['id']}/prices"
    school.put(path, prices_body(school, 1, 1, 1, 1), role="director")
    copied = school.post(f"{path}/copy", role="director")
    assert copied.status_code == 200
    assert copied.json() == prices_body(school, 200)
    assert school.get(path).json() == prices_body(school, 200)


def test_nothing_to_copy(school):
    year = school.year()
    later = school.year("2027/28", 2027)
    school.put(f"/years/{later['id']}/prices", prices_body(school), role="director")
    refused(
        school.post(f"/years/{year['id']}/prices/copy", role="director"),
        409,
        "no_previous_prices",
    )
