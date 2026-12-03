"""Spec 003 Families and teachers."""

from sqlalchemy import select

from songthrush import sample
from songthrush.identity.models import Account


def at(world, service, signed_in):
    """The same signed-in person, on another service."""
    client = world.client(service)
    client.cookies.update(dict(signed_in.cookies))
    return client


def staff_of(world):
    """Director, office and teacher, and school has heard about their accounts."""
    director = world.director()
    world.staff(director, "office", "kancelar@example.com")
    world.staff(director, "teacher", "ucitel@example.com")
    world.deliver("school")
    return director, world.login("kancelar@example.com"), world.login("ucitel@example.com")


def parent_signs_in(world, email):
    client = world.client()
    assert client.post("/api/identity/parent-link", json={"email": email}).status_code == 202
    [event] = [e for e in world.deliver() if e.payload.get("to") == email]
    token = event.payload["body"].split("#token=")[1].split()[0]
    response = client.post("/api/identity/parent-link/redeem", json={"token": token})
    assert response.status_code == 200, response.text
    return at(world, "school", client)


FAMILY = {
    "email": "Novakova@example.com",
    "name": "Jana Nováková",
    "phone": "+420 000 000 001",
    "language": "cs",
    "students": [
        {"name": "Eliška Nováková", "birth_date": "2016-04-02"},
        {"name": "Tomáš Novák", "birth_date": "2019-11-20"},
    ],
}
ADULT = {
    "email": "smith@example.com",
    "name": "John Smith",
    "phone": "+420 000 000 002",
    "language": "en",
    "students": [{"name": "John Smith", "birth_date": "1961-01-15"}],
}


def test_a1_the_office_keeps_families_with_their_students(world):
    _, office, teacher = staff_of(world)
    school = at(world, "school", office)

    made = school.post("/api/school/families", json=FAMILY)
    assert made.status_code == 201, made.text
    assert school.post("/api/school/families", json=ADULT).status_code == 201
    world.deliver("identity", source="school")

    saved = {f["email"]: f for f in school.get("/api/school/families").json()}
    two = saved["novakova@example.com"]
    assert (two["phone"], two["language"], len(two["students"])) == (FAMILY["phone"], "cs", 2)
    one = saved["smith@example.com"]
    assert (one["language"], [s["birth_date"] for s in one["students"]]) == ("en", ["1961-01-15"])

    # Each parent signs in with that email and sees only their own family.
    parent = parent_signs_in(world, "smith@example.com")
    assert parent.get("/api/school/my/family").json() == one
    assert parent.get("/api/school/families").status_code == 403
    assert at(world, "school", teacher).get("/api/school/families").status_code == 403

    # A new sign-in email moves the account and signs the old one out.
    moved = {**one, "email": "john@example.com"}
    assert school.put(f"/api/school/families/{one['id']}", json=moved).status_code == 200
    world.deliver("identity", source="school")
    world.deliver("school")
    assert parent.get("/api/school/my/family").status_code == 401
    assert (
        parent_signs_in(world, "john@example.com").get("/api/school/my/family").status_code == 200
    )

    for taken in ("novakova@example.com", "ucitel@example.com"):
        assert (
            school.post("/api/school/families", json={**ADULT, "email": taken}).status_code == 409
        )
    for wrong in (
        {**ADULT, "students": []},
        {**ADULT, "language": "de"},
        {**ADULT, "students": [{"name": "X", "birth_date": "2999-01-01"}]},
    ):
        assert school.post("/api/school/families", json=wrong).status_code == 422


def test_a2_photo_answers_and_a_family_that_left(world):
    _, office, _ = staff_of(world)
    school = at(world, "school", office)
    family = school.post("/api/school/families", json=FAMILY).json()
    other = school.post("/api/school/families", json=ADULT).json()
    world.deliver("identity", source="school")
    assert [s["photo"] for s in family["students"]] == [False, False]
    assert family["left_on"] is None

    parent = parent_signs_in(world, "novakova@example.com")
    first = family["students"][0]["id"]
    url = f"/api/school/my/students/{first}/photo"
    assert parent.put(url, json={"photo": True}).status_code == 200
    stranger = f"/api/school/my/students/{other['students'][0]['id']}/photo"
    assert parent.put(stranger, json={"photo": True}).status_code == 404

    left = school.get("/api/school/families").json()
    [mine] = [f for f in left if f["id"] == family["id"]]
    assert [s["photo"] for s in mine["students"]] == [True, False]

    # The office marks the family as left; an answer that it does not send stays.
    students = [{k: v for k, v in s.items() if k != "photo"} for s in mine["students"]]
    changed = {**mine, "left_on": "2027-01-31", "students": students}
    saved = school.put(f"/api/school/families/{family['id']}", json=changed).json()
    assert saved["left_on"] == "2027-01-31"
    assert [s["photo"] for s in saved["students"]] == [True, False]
    assert parent.put(url, json={"photo": False}).json()["students"][0]["photo"] is False


def test_a3_the_office_keeps_teachers_with_their_subjects(world):
    director, office, teacher = staff_of(world)
    school = at(world, "school", office)
    violin = school.post("/api/school/instruments", json={"name": "Housle"}).json()["id"]
    group = {"name": "Soubor", "kind": "ensemble", "min_age": 8, "max_age": 99}
    group = school.post("/api/school/groups", json={**group, "size_limit": 9, "length_minutes": 60})
    ensemble = group.json()["id"]

    [record] = school.get("/api/school/teachers").json()
    account = teacher.get("/api/identity/me").json()["id"]
    assert (record["id"], record["email"], record["instruments"]) == (
        account,
        "ucitel@example.com",
        [],
    )
    url = f"/api/school/teachers/{account}"
    data = {"phone": "+420 000 000 100", "instruments": [violin], "groups": [ensemble]}
    assert school.put(url, json=data).status_code == 200
    [record] = school.get("/api/school/teachers").json()
    assert {key: record[key] for key in data} == data

    assert school.put(url, json={**data, "instruments": [999]}).status_code == 422
    assert at(world, "school", teacher).put(url, json=data).status_code == 403
    office_id = office.get("/api/identity/me").json()["id"]
    assert school.put(f"/api/school/teachers/{office_id}", json=data).status_code == 404

    assert office.post(f"/api/identity/staff/{account}/close").status_code == 204
    world.deliver("school")
    assert school.get("/api/school/teachers").json()[0]["active"] is False


def test_a4_a_teacher_enters_hours_for_each_building_and_the_office_edits_them(world):
    _, office, teacher = staff_of(world)
    school = at(world, "school", office)

    def building(name, opens, closes):
        hours = [{"weekday": 0, "opens": opens, "closes": closes}]
        return school.post("/api/school/buildings", json={"name": name, "hours": hours}).json()[
            "id"
        ]

    main = building("Hlavní", "13:00", "20:00")
    garden = building("Zahrada", "14:00", "19:00")
    mine = at(world, "school", teacher)
    hours = [
        {"building_id": main, "weekday": 0, "start": "13:00", "end": "16:00"},
        {"building_id": garden, "weekday": 0, "start": "17:00", "end": "19:00"},
    ]
    saved = mine.put("/api/school/my/hours", json={"hours": hours})
    assert saved.status_code == 200, saved.text
    own = mine.get("/api/school/my/teaching").json()
    assert own["teacher"]["hours"] == hours
    assert [b["name"] for b in own["buildings"]] == ["Hlavní", "Zahrada"]

    for wrong in (
        {**hours[1], "start": "13:00"},  # before the garden house opens
        {**hours[1], "end": "19:30"},
        {**hours[1], "weekday": 1},  # closed that day
        {**hours[1], "end": "17:00"},
        {**hours[1], "building_id": 999},
        hours[0],  # a building and weekday twice
    ):
        response = mine.put("/api/school/my/hours", json={"hours": [hours[0], wrong]})
        assert response.status_code == 422, wrong

    account = own["teacher"]["id"]
    url = f"/api/school/teachers/{account}/hours"
    assert school.put(url, json={"hours": hours[:1]}).status_code == 200
    assert mine.get("/api/school/my/teaching").json()["teacher"]["hours"] == hours[:1]
    assert mine.put(url, json={"hours": []}).status_code == 403
    assert school.put("/api/school/my/hours", json={"hours": []}).status_code == 403


def test_a5_the_sample_command_adds_made_up_teachers_and_families(world, monkeypatch):
    director = world.director()
    world.deliver("school")
    school = at(world, "school", director)

    def load():
        for service in sample.SERVICES:
            monkeypatch.setenv("SERVICE", service)
            monkeypatch.setenv("DATABASE_URL", world.app(service).state.settings.database_url)
            assert sample.main() == 0
        world.deliver("identity", source="school")

    assert school.get("/api/school/families").json() == []
    load()
    teachers = school.get("/api/school/teachers").json()
    families = school.get("/api/school/families").json()
    assert len(teachers) == 22
    assert 38 <= len(families) <= 42
    assert all(t["instruments"] or t["groups"] for t in teachers)
    assert all(t["hours"] for t in teachers)
    people = teachers + families
    assert all(p["email"].endswith("@example.com") for p in people)
    assert all(p["phone"].startswith("+420 000 ") for p in people)

    # The hours pass the same rules as hours typed by hand.
    for teacher in teachers:
        url = f"/api/school/teachers/{teacher['id']}/hours"
        assert school.put(url, json={"hours": teacher["hours"]}).status_code == 200

    with world.db() as db:
        accounts = {a.email: a.role for a in db.scalars(select(Account))}
    assert {accounts[t["email"]] for t in teachers} == {"teacher"}
    assert {accounts[f["email"]] for f in families} == {"parent"}

    load()  # a second run adds nothing
    assert len(school.get("/api/school/teachers").json()) == 22
    assert school.get("/api/school/families").json() == families
