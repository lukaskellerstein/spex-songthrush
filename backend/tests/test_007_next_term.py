"""Spec 007 Confirm the next term."""

import pytest
from test_004_timetable import MONDAY
from test_008_attendance import Term

LAST = "2031-01-20"


class NextTerm(Term):
    def open(self, last_date=LAST):
        return self.api.post("/api/school/confirmation", json={"last_date": last_date})

    def overview(self):
        response = self.api.get("/api/school/confirmation")
        assert response.status_code == 200, response.text
        return response.json()

    def answers(self):
        return {p["student"]: p["answer"] for p in self.overview()["round"]["places"]}

    def places(self, parent):
        response = parent.get("/api/school/my/confirmations")
        assert response.status_code == 200, response.text
        return {p["student"]: p for p in response.json()}

    def answer(self, parent, place, what="confirm"):
        return parent.post(f"/api/school/my/confirmations/{place['id']}/{what}")

    def second_term(self):
        response = self.api.get("/api/school/timetable?year=2030&term=2")
        assert response.status_code == 200, response.text
        return response.json()


@pytest.fixture
def term(world, monkeypatch):
    return NextTerm(world, monkeypatch)


def test_a1_the_office_opens_confirmation_and_parents_see_their_places_or_decline(term):
    term.solo()
    term.ensemble()
    term.now_is("2031-01-06T10:00")
    assert term.overview() == {
        "next": {"year": 2030, "term": 2, "starts_on": "2031-02-03"},
        "round": None,
    }
    assert term.open("2031-01-05").json()["detail"] == "bad_date"  # past
    assert term.open("2031-02-03").json()["detail"] == "bad_date"  # the term has begun
    assert term.open().status_code == 200
    assert term.answers() == {"novak 0": None, "smith 0": None, "smith 1": None}
    assert term.teaching().get("/api/school/confirmation").status_code == 403

    novak = term.sign_in_parent("novak@example.com")
    smith = term.sign_in_parent("smith@example.com")
    [anna] = term.places(novak).values()
    assert (anna["course"], anna["weekday"], anna["start"]) == ("Housle", MONDAY, "15:00")
    assert (anna["teacher"], anna["last_date"], anna["answer"]) == (
        "ucitel@example.com",
        LAST,
        None,
    )
    assert sorted(term.places(smith)) == ["smith 0", "smith 1"]

    assert term.answer(smith, anna).status_code == 404  # not their child
    assert term.answer(novak, anna, "decline").status_code == 204
    assert term.answer(novak, anna).json()["detail"] == "already_answered"
    assert term.places(novak)["novak 0"]["answer"] == "declined"
    assert term.answers() == {"novak 0": "declined", "smith 0": None, "smith 1": None}
    assert term.second_term() == []


def test_a2_a_confirmed_place_has_the_same_time_and_teacher_in_the_next_term(term):
    violin, group = term.solo(), term.ensemble()
    term.now_is("2031-01-06T10:00")
    assert term.open().status_code == 200
    # Until the date, nothing else can be planned on a place that waits for its answer.
    term.refused("teacher_busy", [term.ben], term=2)
    term.refused("room_busy", [term.ben], term=2, teacher_id=term.other)

    term.now_is(f"{LAST}T23:00")  # the whole last day counts
    novak = term.sign_in_parent("novak@example.com")
    smith = term.sign_in_parent("smith@example.com")
    [anna] = term.places(novak).values()
    assert term.answer(novak, anna).status_code == 204
    for place in term.places(smith).values():
        assert term.answer(smith, place).status_code == 204

    keys = ("weekday", "start", "end", "teacher_id", "room_id", "instrument_id", "group_id")
    planned = term.second_term()
    assert [[w[k] for k in keys] for w in planned] == [
        [w[k] for k in keys] for w in (violin, group)
    ]
    assert [[s["student_id"] for s in w["students"]] for w in planned] == [
        [term.anna],
        [term.cyril, term.dana],
    ]
    assert term.dates(planned[0])[0].isoformat() == "2031-02-03"
    assert set(term.answers().values()) == {"confirmed"}


def test_a3_after_the_date_an_unconfirmed_place_is_free_for_the_first_waiting(term):
    term.solo()
    term.planned([term.ben], start="17:00")
    # They apply in the year of the test: older applications would be deleted.
    term.now_is("2031-01-06T10:00")
    public = term.world.client("school")
    for child in ("Eva", "Ota"):
        data = {
            "parent_name": child,
            "email": f"{child.lower()}@example.com",
            "phone": "1",
            "language": "cs",
            "child_name": child,
            "birth_date": "2021-05-05",
            "instrument_id": term.violin,
            "days": [MONDAY],
            "notice_seen": True,
        }
        assert public.post("/api/school/apply", json=data).status_code == 202
    assert term.open().status_code == 200
    novak = term.sign_in_parent("novak@example.com")
    places = term.places(novak)
    assert term.answer(novak, places["novak 0"]).status_code == 204

    term.now_is("2031-01-21T00:30")
    novak = term.sign_in_parent("novak@example.com")
    assert term.places(novak) == {}
    assert term.answer(novak, places["novak 1"]).json()["detail"] == "confirmation_closed"
    assert term.open("2031-01-25").json()["detail"] == "confirmation_closed"
    app = term.world.app("school")
    for _ in range(2):  # safe to run again
        for job in app.state.jobs:
            with app.state.sessions.begin() as db:
                job(db)

    found = {p["student"]: p for p in term.overview()["round"]["places"]}
    assert (found["novak 0"]["answer"], found["novak 0"]["first_waiting"]) == ("confirmed", None)
    assert (found["novak 1"]["answer"], found["novak 1"]["first_waiting"]) == ("released", "Eva")
    [waiting] = term.api.get("/api/school/waiting").json()
    assert waiting["first"]["student"] == "Eva"
    assert [(f["term"], f["start"]) for f in waiting["freed"]] == [(2, "17:00")]
    # The confirmed place is not touched; the other can be planned for someone else.
    assert [w["start"] for w in term.second_term()] == ["15:00"]
    term.planned([term.cyril], term=2, start="17:00")
