"""A family thirty days behind with an invoice gets no place for the next term."""

import pytest
from billed import Billed


@pytest.fixture
def school(world):
    """Anna's family never pays its term 1 invoice, Ben's does."""
    world.at("2026-08-18T09:00")
    school = Billed(world).build()
    school.anna = school.place("Anna")
    school.place("Ben", start="15:00")
    school.drafts()
    school.send()
    pay(school, "Ben")
    world.at("2027-01-04T09:00")
    world.jobs()
    return school


def pay(school, name):
    parent = school.world.client("billing", "parent", school.parents[name])
    started = parent.post(f"/my/invoices/{school.invoices(name)[0]['id']}/card")
    parent.post(f"/my/card/{started['payment_id']}", {"answer": "success"})
    school.world.flush()  # no daily job: the block lifts at once


def parent(school, name):
    return school.world.client("school", "parent", school.parents[name])


def open_round(school):
    school.office.post("/reenrolment", {
        "from_term_id": school.term(1)["id"], "term_id": school.term(2)["id"],
        "deadline": "2027-01-15"})
    school.world.flush()


def marks(school) -> dict[str, bool]:
    return {a["student"]: a["unpaid"] for a in school.office.get("/reenrolment")[0]["answers"]}


def confirm(school, name, go_on=True, expect=None):
    item = parent(school, name).get("/my/reenrolment")[0]
    return parent(school, name).post(
        f"/my/reenrolment/{item['id']}", {"go_on": go_on}, expect=expect)


def next_term(school, student="Anna", start="16:00", expect=None):
    return school.place(student, term=2, start=start, start_date="2027-02-01", expect=expect)


def apply_sibling(school) -> dict:
    school.world.client("school", None).post("/public/apply", {
        "parent_name": "P Anna", "email": "Anna@example.test", "phone": "+420123",
        "first_name": "Sofie", "last_name": "X", "birth_date": "2016-01-01",
        "course_id": school.courses["violin"], "minutes": 45, "privacy": True})
    return school.office.get("/applications")[0]


def offer(school, application, term=2, start="17:00", start_date="2027-02-01", expect=None):
    return school.office.post(f"/applications/{application['id']}/offer", {
        "student_id": application["student_id"], "start_date": start_date,
        "slot": school.slot(term=term, start=start)}, expect=expect)


def answer_offer(school, application, accept, expect=None):
    return parent(school, "Anna").post(
        f"/my/applications/{application['id']}/answer", {"accept": accept}, expect=expect)


def test_007_a5_the_office_list_marks_unpaid_families(school):
    open_round(school)
    assert marks(school) == {"Anna X": True, "Ben X": False}


def test_007_a6_an_unpaid_family_cannot_confirm_but_can_say_no(school):
    open_round(school)
    assert parent(school, "Anna").get("/my/reenrolment")[0]["unpaid"] is True
    assert confirm(school, "Anna", expect=422)["detail"] == "unpaid_no_place"
    assert confirm(school, "Ben")["answer"] == "yes"
    assert confirm(school, "Anna", go_on=False)["answer"] == "no"


def test_007_a6_the_held_time_expires_after_the_date(school):
    open_round(school)
    school.world.at("2027-01-16T06:00")
    school.world.jobs()
    assert parent(school, "Anna").get("/my/reenrolment")[0]["answer"] == "expired"


def test_007_a7_no_next_term_offer_place_or_acceptance(school):
    application = apply_sibling(school)
    assert offer(school, application, expect=422)["detail"] == "family_unpaid"
    assert next_term(school, expect=422)["detail"] == "family_unpaid"
    # The current term is not affected.
    school.place("Anna", start="18:00", weekday=1, start_date="2027-01-11")


def test_007_a7_an_earlier_offer_cannot_be_accepted(world):
    world.at("2026-08-18T09:00")
    school = Billed(world).build()
    school.place("Anna")
    school.drafts()
    school.send()
    world.at("2026-09-20T09:00")
    application = apply_sibling(school)
    offer(school, application, start_date="2027-02-01")
    world.at("2026-10-10T09:00")
    world.jobs()
    assert answer_offer(school, application, True, expect=422)["detail"] == "unpaid_no_place"
    assert answer_offer(school, application, False)["status"] == "declined"


def test_007_a8_payment_lifts_everything_at_once(school):
    open_round(school)
    application = apply_sibling(school)
    pay(school, "Anna")
    assert marks(school) == {"Anna X": False, "Ben X": False}
    assert confirm(school, "Anna")["answer"] == "yes"
    offer(school, application)
    assert answer_offer(school, application, True)["status"] == "accepted"
    next_term(school, "Anna", start="18:00")


def test_007_a9_the_email_says_that_payment_comes_first(school):
    open_round(school)

    def asked(name):
        return [m for m in school.world.mail(f"{name.lower()}@example.test") if "Pokračuje" in m]

    [anna], [ben] = asked("Anna"), asked("Ben")
    assert "zaplatit" in anna and "/parent/invoices" in anna
    assert "zaplatit" not in ben
