"""Spec 002 School setup."""

from songthrush import sample


def office_of(world):
    director = world.director()
    world.staff(director, "office", "kancelar@example.com")
    world.staff(director, "teacher", "ucitel@example.com")
    return director, world.login("kancelar@example.com"), world.login("ucitel@example.com")


def at(world, service, signed_in):
    """The same signed-in person, on another service."""
    client = world.client(service)
    client.cookies.update(dict(signed_in.cookies))
    return client


YEAR = {
    "term1_start": "2026-09-01",
    "term1_end": "2027-01-31",
    "term2_start": "2027-02-01",
    "term2_end": "2027-06-30",
    "breaks": [{"name": "Podzimní prázdniny", "start": "2026-10-29", "end": "2026-10-30"}],
}


def test_a1_the_office_enters_a_building_with_hours_and_rooms(world):
    _, office, teacher = office_of(world)
    school = at(world, "school", office)
    hours = [{"weekday": 0, "opens": "13:00", "closes": "20:00"}]

    made = school.post("/api/school/buildings", json={"name": "Hlavní", "hours": hours})
    assert made.status_code == 201, made.text
    building = made.json()["id"]
    room = {"name": "Sál", "piano": False, "grand_piano": True, "drum_room": False, "size": 20}
    added = school.post(f"/api/school/buildings/{building}/rooms", json=room)
    assert added.status_code == 201, added.text
    drums = {"name": "Bicí", "drum_room": True, "size": 3}
    assert school.post(f"/api/school/buildings/{building}/rooms", json=drums).status_code == 201

    [saved] = school.get("/api/school/buildings").json()
    assert saved["hours"] == hours
    rooms = {r["name"]: r for r in saved["rooms"]}
    # A grand piano is a piano.
    assert rooms["Sál"] == {**room, "piano": True, "id": added.json()["id"]}
    assert (rooms["Bicí"]["drum_room"], rooms["Bicí"]["piano"]) == (True, False)

    changed = {**room, "grand_piano": False, "piano": True, "size": 18}
    assert school.put(f"/api/school/rooms/{added.json()['id']}", json=changed).status_code == 200
    renamed = {"name": "Hlavní budova", "hours": []}
    assert school.put(f"/api/school/buildings/{building}", json=renamed).status_code == 200
    [saved] = school.get("/api/school/buildings").json()
    assert (saved["name"], saved["hours"]) == ("Hlavní budova", [])
    assert {r["name"]: r["size"] for r in saved["rooms"]}["Sál"] == 18

    assert school.post("/api/school/buildings", json=renamed).status_code == 409
    backwards = {"name": "X", "hours": [{"weekday": 0, "opens": "20:00", "closes": "13:00"}]}
    assert school.post("/api/school/buildings", json=backwards).status_code == 422
    other = at(world, "school", teacher)
    assert other.post("/api/school/buildings", json={"name": "Y"}).status_code == 403


def test_a2_a_school_year_has_terms_holidays_breaks_and_teaching_days(world):
    _, office, _ = office_of(world)
    school = at(world, "school", office)

    made = school.post("/api/school/years", json=YEAR)
    assert made.status_code == 201, made.text
    year = school.get("/api/school/years/2026").json()
    assert year["label"] == "2026/27"
    holidays = [h["date"] for h in year["holidays"]]
    assert holidays == [
        "2026-09-28",
        "2026-10-28",
        "2026-11-17",
        "2026-12-24",
        "2026-12-25",
        "2026-12-26",
        "2027-01-01",
        "2027-03-26",  # Good Friday
        "2027-03-29",  # Easter Monday
        "2027-05-01",
        "2027-05-08",
    ]
    days = set(year["teaching_days"])
    assert {"2026-09-01", "2026-10-27", "2027-01-31", "2027-02-01", "2027-06-30"} <= days
    assert not days & {*holidays, "2026-10-29", "2026-10-30", "2026-08-31", "2027-07-01"}
    # 303 days of terms, less 11 holidays and 2 days of break.
    assert len(days) == 290

    more = {**YEAR, "breaks": [{"name": "Pololetí", "start": "2027-01-29", "end": "2027-01-29"}]}
    assert school.put("/api/school/years/2026", json=more).status_code == 200
    days = school.get("/api/school/years/2026").json()["teaching_days"]
    assert "2027-01-29" not in days and "2026-10-29" in days

    assert school.post("/api/school/years", json=YEAR).status_code == 409
    for wrong in (
        {**YEAR, "term2_start": "2027-01-15"},
        {**YEAR, "breaks": [{"name": "X", "start": "2026-10-30", "end": "2026-10-29"}]},
        {**YEAR, "breaks": [{"name": "X", "start": "2027-07-05", "end": "2027-07-06"}]},
    ):
        assert school.put("/api/school/years/2026", json=wrong).status_code == 422


def test_a3_the_office_enters_individual_and_group_courses(world):
    _, office, teacher = office_of(world)
    school = at(world, "school", office)
    instruments = ["Klavír", "Housle", "Violoncello", "Kytara", "Flétna", "Bicí", "Zpěv"]
    for name in instruments:
        assert school.post("/api/school/instruments", json={"name": name}).status_code == 201
    groups = [
        *[("theory", f"Teorie {n}", n, 7, 99, 10, 45) for n in (1, 2, 3, 4)],
        ("songbirds", "Little Songbirds", None, 4, 6, 8, 45),
        ("ensemble", "Soubor A", None, 8, 18, 12, 60),
        ("ensemble", "Soubor B", None, 15, 99, 15, 60),
    ]
    fields = ("kind", "name", "level", "min_age", "max_age", "size_limit", "length_minutes")
    for group in groups:
        response = school.post("/api/school/groups", json=dict(zip(fields, group, strict=True)))
        assert response.status_code == 201, response.text

    courses = school.get("/api/school/courses").json()
    assert sorted(i["name"] for i in courses["instruments"]) == sorted(instruments)
    assert courses["lengths"] == [30, 45, 60]
    saved = {g["name"]: tuple(g[field] for field in fields) for g in courses["groups"]}
    assert saved == {group[1]: group for group in groups}

    songbirds = next(g for g in courses["groups"] if g["kind"] == "songbirds")
    url = f"/api/school/groups/{songbirds['id']}"
    assert school.put(url, json={**songbirds, "size_limit": 9}).status_code == 200
    assert school.put(url, json={**songbirds, "min_age": 7}).status_code == 422
    first = courses["instruments"][0]["id"]
    renamed = school.put(f"/api/school/instruments/{first}", json={"name": "Varhany"})
    assert renamed.status_code == 200
    assert school.post("/api/school/instruments", json={"name": "Varhany"}).status_code == 409
    other = at(world, "school", teacher)
    assert other.post("/api/school/instruments", json={"name": "Harfa"}).status_code == 403


def test_a4_only_the_director_sets_prices_for_one_year_at_a_time(world):
    director, office, teacher = office_of(world)
    boss = at(world, "billing", director)

    def prices(year):
        return boss.get(f"/api/billing/prices/{year}").json()["prices"]

    first = {"individual-30": 5400, "theory": 2900}
    assert boss.put("/api/billing/prices/2026", json={"prices": first}).status_code == 200
    second = {"individual-30": 5600}
    assert boss.put("/api/billing/prices/2027", json={"prices": second}).status_code == 200
    assert prices(2026)["individual-30"] == 5400
    assert prices(2027)["individual-30"] == 5600
    assert prices(2027)["theory"] is None
    boss.put("/api/billing/prices/2027", json={"prices": {"individual-30": 5800}})
    assert (prices(2026)["individual-30"], prices(2027)["individual-30"]) == (5400, 5800)

    for who, status in ((office, 403), (teacher, 403), (None, 401)):
        client = at(world, "billing", who) if who else world.client("billing")
        response = client.put("/api/billing/prices/2026", json={"prices": {"theory": 1}})
        assert response.status_code == status
    assert prices(2026)["theory"] == 2900
    for wrong in ({"harp": 100}, {"theory": -1}, {"theory": 10.5}):
        assert boss.put("/api/billing/prices/2026", json={"prices": wrong}).status_code == 422


def test_a5_one_command_loads_the_sample_data(world, monkeypatch):
    director = world.director()
    school = at(world, "school", director)
    billing = at(world, "billing", director)

    def state():
        return (
            school.get("/api/school/buildings").json(),
            school.get("/api/school/years").json(),
            school.get("/api/school/courses").json(),
            billing.get("/api/billing/prices/2026").json()["prices"],
        )

    buildings, years, courses, prices = state()
    assert (buildings, years, courses["instruments"], courses["groups"]) == ([], [], [], [])
    assert set(prices.values()) == {None}

    def load():
        for service in sample.SERVICES:
            monkeypatch.setenv("SERVICE", service)
            monkeypatch.setenv("DATABASE_URL", world.app(service).state.settings.database_url)
            assert sample.main() == 0

    load()
    buildings, years, courses, prices = loaded = state()
    rooms = {b["name"]: b["rooms"] for b in buildings}
    main, garden = rooms["Hlavní budova"], rooms["Zahradní domek"]
    assert (len(buildings), len(main), len(garden)) == (2, 8, 3)
    assert [sum(r[key] for r in main) for key in ("piano", "grand_piano", "drum_room")] == [4, 1, 1]
    assert sum(r["piano"] for r in garden) == 1
    assert max(r["size"] for r in main) == 20
    hours = {
        b["name"]: [(h["weekday"], h["opens"], h["closes"]) for h in b["hours"]] for b in buildings
    }
    assert hours["Hlavní budova"] == [
        *[(day, "13:00", "20:00") for day in range(5)],
        (5, "09:00", "13:00"),
    ]
    assert hours["Zahradní domek"] == [(day, "14:00", "19:00") for day in range(4)]
    assert prices == {
        "individual-30": 5400,
        "individual-45": 7800,
        "individual-60": 10200,
        "theory": 2900,
        "songbirds": 3200,
        "ensemble": 2400,
    }
    [year] = years
    assert [year[k] for k in ("label", "term1_start", "term1_end", "term2_start", "term2_end")] == [
        "2026/27",
        "2026-09-01",
        "2027-01-31",
        "2027-02-01",
        "2027-06-30",
    ]
    assert [(b["start"], b["end"]) for b in year["breaks"]] == [
        ("2026-10-29", "2026-10-30"),
        ("2026-12-23", "2027-01-03"),
        ("2027-01-29", "2027-01-29"),
        ("2027-03-08", "2027-03-12"),
        ("2027-03-25", "2027-03-25"),
    ]
    assert (len(courses["instruments"]), len(courses["groups"])) == (7, 7)

    load()  # a second run adds nothing
    assert state() == loaded
