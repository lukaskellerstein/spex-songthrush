"""A family 30 days late gets no place for a term that has not started, until it pays."""
import pytest
from fastapi.testclient import TestClient

from school_world import D, T, THU, TUE, World, at
from st_common.errors import ApiError
from st_school import handlers, joining, main, models


def code(fn, *a, **kw):
    with pytest.raises(ApiError) as e:
        fn(*a, **kw)
    return e.value.code


def fam(w, e):
    return w.s.get(models.Student, e.student_id).family_id


def late(w, e, blocked=True):
    """What billing says when a family falls 30 days behind, or catches up."""
    handlers.block_changed(w.s, {"family_id": fam(w, e), "blocked": blocked})


def ask(w):
    return joining.open_reenrolment(w.s, w.t1.id, w.t2.id, D(2027, 1, 15))


def next_place(w, e):
    return w.s.query(models.Enrolment).filter_by(previous_id=e.id).one()


def one_student(school):
    w = World(school)
    e = w.enrol()
    at(D(2027, 1, 5))
    return w, e


def test_a_late_family_is_not_offered_the_place_but_the_time_is_held(school):
    w, e = one_student(school)
    late(w, e)
    assert ask(w) == {"asked": 0, "held": 1, "failed": []}
    assert w.events("reenrolment.asked") == []
    assert [(x["family_id"], x["date"]) for x in w.events("reenrolment.held")] == [(fam(w, e), "2027-01-15")]
    assert next_place(w, e).status == "awaiting"
    other = w.apply(email="c@example.com", child="Cyril")
    assert code(w.offer, other, term=w.t2) in ("room_busy", "teacher_busy")


def test_a_late_family_cannot_confirm_but_can_say_it_stops(school):
    w, e = one_student(school)
    ask(w)
    late(w, e)
    assert code(joining.confirm, w.s, next_place(w, e).id) == "unpaid_next_term"
    joining.stop(w.s, next_place(w, e).id)
    assert next_place(w, e).status == "lapsed"


def test_paying_sends_the_offer_at_once(school):
    w, e = one_student(school)
    late(w, e)
    ask(w)
    assert w.events("reenrolment.asked") == []
    late(w, e, False)
    assert [x["date"] for x in w.events("reenrolment.asked")] == ["2027-01-15"]
    joining.confirm(w.s, next_place(w, e).id)
    assert next_place(w, e).status == "active"


def test_falling_behind_after_being_asked_is_told_once(school):
    w, e = one_student(school)
    ask(w)
    late(w, e)
    late(w, e)
    assert len(w.events("reenrolment.held")) == 1


def test_unpaid_at_the_date_the_place_is_freed_and_paying_later_offers_nothing(school):
    w, e = one_student(school)
    late(w, e)
    ask(w)
    at(D(2027, 1, 16))
    joining.lapse_unconfirmed(w.s)
    assert next_place(w, e).status == "lapsed"
    late(w, e, False)
    assert w.events("reenrolment.asked") == []


def test_no_new_place_in_a_term_that_has_not_started(school):
    w, e = one_student(school)
    late(w, e)
    sibling = w.apply(child="Tomas", birth=D(2018, 3, 1))
    assert code(w.offer, sibling, weekday=THU, term=w.t2) == "unpaid_next_term"
    group = joining.create_group_slot(w.s, w.theory.id, w.t2.id, w.anna.id, w.hall.id, THU, T(16))
    singer = w.apply(child="Ema", course=w.theory)
    assert code(joining.offer_group, w.s, singer.id, group.id) == "unpaid_next_term"
    w.offer(sibling, weekday=THU)  # the running term is not affected
    late(w, e, False)
    joining.offer_group(w.s, singer.id, group.id)


def test_an_offer_for_a_later_term_cannot_be_accepted_while_late(school):
    w, e = one_student(school)
    later = w.offer(w.apply(child="Tomas", birth=D(2018, 3, 1)), weekday=THU, term=w.t2)
    now = w.offer(w.apply(child="Ema", birth=D(2016, 3, 1)), weekday=TUE, start=T(17))
    late(w, e)
    assert code(joining.accept, w.s, later.id) == "unpaid_next_term"
    joining.accept(w.s, now.id)
    late(w, e, False)
    joining.accept(w.s, later.id)


def test_the_office_sees_who_goes_on_and_who_is_held_back(school_db):
    with school_db.session() as s:
        w = World(s)
        pays = w.enrol()
        owes = w.enrol(email="b@example.com", child="Bara", weekday=THU)
        at(D(2027, 1, 5))
        late(w, owes)
        ask(w)
        joining.confirm(s, next_place(w, pays).id)
        owes_family, term = fam(w, owes), w.t2.id
    office = TestClient(main.create(school_db), headers={"x-user-id": "u1", "x-role": "office"})

    def rows():
        found = office.get(f"/api/school/reenrolment?term_id={term}").json()
        return [(r["student_name"], r["status"], r["unpaid"]) for r in found]

    assert rows() == [("Bara", "awaiting", True), ("Eliska", "active", False)]
    with school_db.session() as s:
        handlers.block_changed(s, {"family_id": owes_family, "blocked": False})
    assert rows() == [("Bara", "awaiting", False), ("Eliska", "active", False)]
    parent = TestClient(main.create(school_db), headers={"x-user-id": "u2", "x-role": "parent",
                                                         "x-family-id": owes_family})
    assert parent.get(f"/api/school/reenrolment?term_id={term}").status_code == 403
