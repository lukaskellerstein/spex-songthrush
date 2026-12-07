import pytest

from school_world import D, T, THU, TUE, WED, World, at
from st_common import clock
from st_common.errors import ApiError
from st_school import calendar, joining, lessons, models


def code(fn, *a, **kw):
    with pytest.raises(ApiError) as e:
        fn(*a, **kw)
    return e.value.code


def test_czech_holidays_include_easter(school):
    days = dict(calendar.czech_holidays(2027))
    assert D(2027, 3, 26) in days and D(2027, 3, 29) in days and D(2027, 11, 17) in days and len(days) == 13


def test_a_term_has_every_lesson_without_holidays_and_breaks(school):
    w = World(school)
    e = w.enrol(weekday=TUE)
    dates = [lesson.date for _, lesson in w.parts(e)]
    assert len(dates) == 20 and D(2026, 11, 17) not in dates and D(2026, 12, 29) not in dates
    assert (e.total_lessons, e.billable_lessons) == (20, 20)


def test_a_late_starter_is_billed_for_the_lessons_left(school):
    w = World(school)
    at(D(2026, 11, 1))
    e = w.enrol(weekday=TUE, starts=D(2026, 11, 3))
    assert (e.total_lessons, e.billable_lessons) == (20, 11)
    sent = w.events("enrolment.saved")[-1]
    assert (sent["price_code"], sent["total_lessons"], sent["billable_lessons"]) == ("individual_45", 20, 11)


def test_offer_emails_the_parent_and_only_acceptance_reaches_billing(school):
    w = World(school)
    app = w.apply()
    e = w.offer(app)
    assert w.events("place.offered")[0]["family_id"] == app.family_id
    assert w.events("enrolment.saved") == []
    joining.accept(w.s, e.id)
    assert w.events("enrolment.saved")[-1]["status"] == "active"


def test_declining_frees_the_time(school):
    w = World(school)
    e = w.offer(w.apply())
    joining.decline(w.s, e.id)
    w.enrol(email="b@example.com", child="Bara")


@pytest.mark.parametrize("kw,expected", [
    (dict(teacher="boris"), "room_busy"),
    (dict(room="garden"), "teacher_busy"),
    (dict(start=T(15, 45), room="garden"), "travel_time"),
])
def test_nobody_is_in_two_places(school, kw, expected):
    w = World(school)
    w.enrol()
    kw = {k: getattr(w, v) if isinstance(v, str) else v for k, v in kw.items()}
    assert code(w.offer, w.apply(email="b@example.com", child="Bara"), **kw) == expected


def test_thirty_minutes_between_buildings_is_enough(school):
    w = World(school)
    w.enrol()
    w.enrol(email="b@example.com", child="Bara", start=T(16, 15), room=w.garden)


def test_a_student_cannot_have_two_lessons_at_once(school):
    w = World(school)
    w.enrol()
    again = w.apply(course=w.drum_course)
    assert code(w.offer, again, teacher=w.boris, room=w.drums) == "student_busy"


def test_drums_need_the_drum_room_and_piano_a_piano(school):
    w = World(school)
    assert code(w.offer, w.apply(course=w.drum_course), room=w.piano) == "room_unsuitable"
    assert code(w.offer, w.apply(), room=w.drums) == "room_unsuitable"


def test_lessons_only_in_the_teachers_hours_and_open_buildings(school):
    w = World(school)
    assert code(w.offer, w.apply(), start=T(19, 30)) == "building_closed"
    school.query(models.Availability).filter_by(teacher_id=w.anna.id, weekday=WED).delete()
    assert code(w.offer, w.apply(), weekday=WED) == "teacher_unavailable"


def test_group_has_a_size_limit_age_range_and_needs_a_big_enough_room(school):
    w = World(school)
    big = w.s.get(models.Course, w.theory.id)
    big.capacity = 5
    assert code(joining.create_group_slot, w.s, big.id, w.t1.id, w.anna.id, w.drums.id, THU, T(16)) == "room_unsuitable"
    big.capacity = 3
    slot = joining.create_group_slot(w.s, w.theory.id, w.t1.id, w.anna.id, w.hall.id, THU, T(16))
    for i in range(3):
        a = w.apply(email=f"g{i}@example.com", child=f"G{i}", course=w.theory)
        joining.accept(w.s, joining.offer_group(w.s, a.id, slot.id).id)
    full = w.apply(email="g9@example.com", child="G9", course=w.theory)
    assert code(joining.offer_group, w.s, full.id, slot.id) == "group_full"
    old = w.apply(email="old@example.com", child="Old", course=w.theory, birth=D(1990, 1, 1))
    assert code(joining.offer_group, w.s, old.id, slot.id) == "age_outside"
    assert [len(w.parts(e)) for e in school.query(models.Enrolment)] == [19, 19, 19]


def test_waiting_list_is_first_come_first_served(school):
    w = World(school)
    first = w.apply(email="a@example.com", child="A")
    clock.freeze(clock.now().replace(hour=13))
    second = w.apply(email="b@example.com", child="B")
    joining.wait(w.s, second.id)
    joining.wait(w.s, first.id)
    assert [a.id for a in joining.waiting_list(w.s, w.piano_course.id)] == [first.id, second.id]


def test_confirming_keeps_time_and_teacher_and_silence_frees_the_place(school):
    w = World(school)
    stays = w.enrol()
    silent = w.enrol(email="b@example.com", child="Bara", weekday=THU)
    at(D(2027, 1, 5))
    assert joining.open_reenrolment(w.s, w.t1.id, w.t2.id, D(2027, 1, 15)) == {"asked": 2, "held": 0, "failed": []}
    assert joining.open_reenrolment(w.s, w.t1.id, w.t2.id, D(2027, 1, 15))["asked"] == 0
    nxt = {e.previous_id: e for e in school.query(models.Enrolment).filter_by(term_id=w.t2.id)}
    joining.confirm(w.s, nxt[stays.id].id)
    at(D(2027, 1, 16))
    assert code(joining.confirm, w.s, nxt[silent.id].id) == "too_late"
    joining.lapse_unconfirmed(w.s)
    assert (nxt[stays.id].status, nxt[silent.id].status) == ("active", "lapsed")
    slot = school.get(models.Slot, nxt[stays.id].slot_id)
    assert (slot.teacher_id, slot.weekday, slot.start) == (w.anna.id, TUE, T(15))
    assert w.parts(nxt[silent.id]) == []
    w.enrol(email="c@example.com", child="Cyril", weekday=THU, term=w.t2)


def test_a_break_entered_late_removes_those_lessons(school):
    w = World(school)
    e = w.enrol()
    off = calendar.add_day_off(w.s, w.year.id, D(2026, 9, 8), D(2026, 9, 8), "x")
    assert len(w.parts(e)) == 19 and e.total_lessons == 19
    calendar.remove_day_off(w.s, off.id)
    assert len(w.parts(e)) == 20 and e.total_lessons == 20


def test_a_student_who_stops_is_billable_only_up_to_the_last_day(school):
    w = World(school)
    e = w.enrol()
    joining.end(w.s, e.id, D(2026, 9, 15))
    assert (e.billable_lessons, w.events("enrolment.saved")[-1]["billable_lessons"]) == (3, 3)
