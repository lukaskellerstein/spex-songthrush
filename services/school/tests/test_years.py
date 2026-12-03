"""School years, terms and breaks, and the teaching dates that follow."""

import uuid

from .conftest import hours_body, refused, year_body


def test_a_new_year_lists_its_teaching_dates(school):
    year = school.year()
    assert year["name"] == "2026/27"
    first, second = year["terms"]
    assert (first["number"], first["start"], first["end"]) == (1, "2026-09-01", "2027-01-31")
    assert second["number"] == 2
    assert first["teaching_dates"][0] == "2026-09-01"
    assert "2026-09-28" not in first["teaching_dates"]
    assert "2026-09-28" in first["holidays"]
    assert {"2027-03-26", "2027-03-29"} <= set(second["holidays"])
    assert "2026-09-06" not in first["teaching_dates"]  # a Sunday
    assert school.get("/years").json() == [year]
    assert school.get("/years", role="teacher").json() == [year]
    assert school.get("/years", role="director").json() == [year]


def test_breaks_are_added_and_removed(school):
    year = school.year()
    body = {"name": "Podzimní prázdniny", "start": "2026-10-29", "end": "2026-10-30"}
    added = school.post(f"/years/{year['id']}/breaks", body)
    assert added.status_code == 201
    [autumn] = added.json()["breaks"]
    assert (autumn["name"], autumn["start"], autumn["end"]) == tuple(body.values())
    dates = added.json()["terms"][0]["teaching_dates"]
    assert "2026-10-29" not in dates and "2026-10-30" not in dates and "2026-10-31" in dates

    other = school.year("2027/28", 2027)
    refused(school.delete(f"/years/{other['id']}/breaks/{autumn['id']}"), 404, "break_not_found")
    assert school.delete(f"/years/{year['id']}/breaks/{autumn['id']}").status_code == 204
    assert "2026-10-29" in school.get("/years").json()[0]["terms"][0]["teaching_dates"]
    refused(school.delete(f"/years/{year['id']}/breaks/{autumn['id']}"), 404, "break_not_found")


def test_sunday_appears_when_a_building_opens_on_sunday(school):
    school.year()
    school.building(hours=[hours_body(6, "09:00", "12:00")])
    assert "2026-09-06" in school.get("/years").json()[0]["terms"][0]["teaching_dates"]


def test_bad_terms(school):
    body = year_body()
    for terms in (
        [{"start": "2027-01-31", "end": "2026-09-01"}, body["terms"][1]],
        [body["terms"][0], {"start": "2027-01-31", "end": "2027-06-30"}],
        [body["terms"][1], body["terms"][0]],
        [body["terms"][0], {"start": "2027-02-01", "end": "2027-12-31"}],
    ):
        refused(school.post("/years", {**body, "terms": terms}), 422, "terms_invalid")
    refused(school.post("/years", {**body, "terms": body["terms"][:1]}), 422, "invalid_request")
    refused(school.post("/years", {**body, "name": "  "}), 422, "invalid_request")
    assert school.get("/years").json() == []


def test_name_and_dates_are_unique(school):
    school.year()
    refused(school.post("/years", year_body("2026/27", 2028)), 409, "year_exists")
    refused(school.post("/years", year_body("again", 2026)), 409, "year_overlap")
    next_year = school.year("2027/28", 2027)
    path = f"/years/{next_year['id']}"
    refused(school.put(path, year_body("2026/27", 2027)), 409, "year_exists")
    refused(school.put(path, year_body("2027/28", 2026)), 409, "year_overlap")
    assert [y["name"] for y in school.get("/years").json()] == ["2026/27", "2027/28"]


def test_editing_keeps_term_ids_and_breaks_inside(school):
    year = school.year()
    path = f"/years/{year['id']}"
    school.post(f"{path}/breaks", {"name": "Start", "start": "2026-09-02", "end": "2026-09-03"})
    body = year_body("Rok 2026")
    body["terms"][0]["start"] = "2026-09-02"
    changed = school.put(path, body)
    assert changed.status_code == 200
    assert changed.json()["name"] == "Rok 2026"
    assert [t["id"] for t in changed.json()["terms"]] == [t["id"] for t in year["terms"]]
    assert changed.json()["terms"][0]["start"] == "2026-09-02"

    body["terms"][0]["start"] = "2026-09-03"
    refused(school.put(path, body), 422, "break_invalid")
    assert school.get("/years").json()[0]["terms"][0]["start"] == "2026-09-02"


def test_bad_breaks(school):
    year = school.year()
    path = f"/years/{year['id']}/breaks"
    for start, end in (("2026-10-30", "2026-10-29"), ("2026-08-01", "2026-08-02"),
                       ("2027-06-30", "2027-07-01")):  # fmt: skip
        refused(school.post(path, {"name": "x", "start": start, "end": end}), 422, "break_invalid")
    body = {"name": "x", "start": "2026-10-29", "end": "2026-10-30"}
    refused(school.post(f"/years/{uuid.uuid4()}/breaks", body), 404, "year_not_found")
    refused(school.put(f"/years/{uuid.uuid4()}", year_body()), 404, "year_not_found")
