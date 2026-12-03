import pytest

from school_world import D, T, THU, TUE, World, at
from st_common.errors import ApiError
from st_school import concerts, joining, lessons, models, people


def code(fn, *a, **kw):
    with pytest.raises(ApiError) as e:
        fn(*a, **kw)
    return e.value.code


def setup_one(school):
    w = World(school)
    e = w.enrol()
    return w, e, w.parts(e)  # (participant, lesson) in date order: 1, 8, 15, 22 Sep ...


def free(w, day, start=T(17)):
    return lessons.offer_free_time(w.s, w.anna.id, w.piano.id, day, start, 45)


def fam(w, e):
    return w.s.get(models.Student, e.student_id).family_id


def test_excuse_24_hours_ahead_counts_later_does_not(school):
    w, e, parts = setup_one(school)
    at(D(2026, 8, 31), 15, 0)
    lessons.excuse(w.s, fam(w, e), parts[0][0].id)
    assert parts[0][0].mark == "excused"
    at(D(2026, 9, 7), 15, 1)
    lessons.excuse(w.s, fam(w, e), parts[1][0].id)
    assert parts[1][0].mark == "not_excused"
    assert code(lessons.excuse, w.s, "someone-else", parts[2][0].id) == "not_found"


def test_teacher_marks_after_the_lesson_and_only_their_own(school):
    w, e, parts = setup_one(school)
    pid = parts[0][0].id
    at(D(2026, 9, 1), 14)
    assert code(lessons.mark, w.s, w.anna.id, pid, "attended", None) == "not_yet"
    at(D(2026, 9, 1), 16)
    assert code(lessons.mark, w.s, w.boris.id, pid, "attended", None) == "not_found"
    lessons.mark(w.s, w.anna.id, pid, "attended", "Scales")
    assert (parts[0][0].mark, parts[0][0].note) == ("attended", "Scales")
    assert w.events("lesson.saved")[-1]["state"] == "taught"


def test_make_up_rules(school):
    w, e, parts = setup_one(school)
    at(D(2026, 8, 25))
    excused1, excused2, teacher_cancelled = parts[0][0], parts[1][0], parts[2][0]
    lessons.excuse(w.s, fam(w, e), excused1.id)
    lessons.excuse(w.s, fam(w, e), excused2.id)
    lessons.cancel(w.s, parts[2][1].id, by="teacher")
    assert w.events("lesson.cancelled")[-1]["same_day"] is False
    f1, f2, f3 = free(w, D(2026, 9, 3)), free(w, D(2026, 9, 10)), free(w, D(2026, 9, 17))
    lessons.book(w.s, fam(w, e), excused1.id, f1.id)
    assert w.events("makeup.booked")
    # one make-up for excused lessons per course and term
    assert code(lessons.book, w.s, fam(w, e), excused2.id, f2.id) == "no_make_up"
    # cancelled by the teacher: always
    lessons.book(w.s, fam(w, e), teacher_cancelled.id, f2.id)
    assert code(lessons.book, w.s, fam(w, e), teacher_cancelled.id, f3.id) == "no_make_up"


def test_a_free_time_goes_to_one_family_and_needs_24_hours(school):
    w, e, parts = setup_one(school)
    other = w.enrol(email="b@example.com", child="Bara", weekday=THU)
    f = free(w, D(2026, 9, 7))
    lessons.cancel(w.s, parts[0][1].id, by="teacher")
    lessons.cancel(w.s, w.parts(other)[0][1].id, by="teacher")
    at(D(2026, 9, 6), 18)
    assert code(lessons.book, w.s, fam(w, e), parts[0][0].id, f.id) == "too_late"
    at(D(2026, 9, 5))
    lessons.book(w.s, fam(w, e), parts[0][0].id, f.id)
    assert code(lessons.book, w.s, fam(w, other), w.parts(other)[0][0].id, f.id) == "time_taken"


def test_a_family_that_has_not_paid_cannot_book(school):
    w, e, parts = setup_one(school)
    lessons.cancel(w.s, parts[0][1].id, by="teacher")
    w.s.get(models.Family, fam(w, e)).blocked = True
    f = free(w, D(2026, 9, 3))
    assert code(lessons.book, w.s, fam(w, e), parts[0][0].id, f.id) == "unpaid_block"


def test_excusing_a_make_up_in_time_gives_the_right_back(school):
    w, e, parts = setup_one(school)
    lessons.cancel(w.s, parts[0][1].id, by="teacher")
    f = free(w, D(2026, 9, 3))
    booked = lessons.book(w.s, fam(w, e), parts[0][0].id, f.id)
    lessons.excuse(w.s, fam(w, e), booked.id)
    lessons.book(w.s, fam(w, e), parts[0][0].id, f.id)


def test_money_back_at_term_end_only_for_teacher_and_school_cancellations(school):
    w, e, parts = setup_one(school)
    at(D(2026, 8, 25))
    lessons.excuse(w.s, fam(w, e), parts[0][0].id)           # excused: no money
    lessons.cancel(w.s, parts[1][1].id, by="teacher")         # never made up: money
    lessons.cancel(w.s, parts[2][1].id, by="school")          # made up: nothing
    f = free(w, D(2026, 9, 17))
    booked = lessons.book(w.s, fam(w, e), parts[2][0].id, f.id)
    at(D(2026, 9, 17), 18)
    lessons.mark(w.s, w.anna.id, booked.id, "attended", None)
    lessons.run_refunds(w.s)
    assert w.events("refund.due") == []                       # term not over
    at(D(2027, 2, 1))
    lessons.run_refunds(w.s)
    lessons.run_refunds(w.s)
    assert [r["date"] for r in w.events("refund.due")] == ["2026-09-08"]


def test_teacher_ill_cancels_all_their_lessons_in_one_step(school):
    w, e, parts = setup_one(school)
    w.enrol(email="b@example.com", child="Bara", weekday=THU)
    at(D(2026, 9, 1), 8)
    assert lessons.cancel_teacher_days(w.s, w.anna.id, D(2026, 9, 1), D(2026, 9, 3)) == 2
    sent = w.events("lesson.cancelled")
    assert [p["same_day"] for p in sent] == [True, False]


def test_a_cancelled_group_lesson_moves_and_has_no_make_up(school):
    w = World(school)
    slot = joining.create_group_slot(w.s, w.theory.id, w.t1.id, w.anna.id, w.hall.id, THU, T(16))
    en = joining.offer_group(w.s, w.apply(course=w.theory).id, slot.id)
    joining.accept(w.s, en.id)
    part, lesson = w.parts(en)[0]
    lessons.cancel(w.s, lesson.id, by="teacher")
    assert code(lessons.book, w.s, fam(w, en), part.id, free(w, D(2026, 9, 9)).id) == "no_make_up"
    assert [x.id for x in lessons.to_move(w.s)] == [lesson.id]
    lessons.move(w.s, lesson.id, D(2026, 9, 4), T(16), w.hall.id)
    assert (lesson.state, lesson.date) == ("scheduled", D(2026, 9, 4)) and lessons.to_move(w.s) == []


def test_a_closed_month_cannot_be_marked(school):
    w, e, parts = setup_one(school)
    w.s.add(models.ClosedMonth(year=2026, month=9))
    at(D(2026, 10, 2))
    assert code(lessons.mark, w.s, w.anna.id, parts[0][0].id, "attended", None) == "month_closed"


def test_a_concert_cancels_clashing_lessons_by_the_school(school):
    w, e, parts = setup_one(school)
    c = concerts.create(w.s, "Winter", D(2026, 12, 15), T(15), T(18), w.hall.id)
    assert parts[0][1].state == "scheduled"
    concerts.add_item(w.s, c.id, e.student_id, w.anna.id, "Minuet")
    clash = [x for _, x in w.parts(e) if x.date == D(2026, 12, 15)][0]
    assert (clash.state, clash.cancelled_by) == ("cancelled", "school")


def test_a_teacher_sees_only_their_own_students(school):
    w, e, parts = setup_one(school)
    w.enrol(email="b@example.com", child="Bara", weekday=THU, teacher=w.boris)
    mine = people.teacher_students(w.s, w.anna.id)
    assert [m["name"] for m in mine] == ["Eliska"]
    assert set(mine[0]) == {"id", "name", "parent_phone", "parent_email", "notes"}


def test_a_family_that_left_is_erased_after_one_year(school):
    w, e, parts = setup_one(school)
    family_id = fam(w, e)
    people.mark_left(w.s, family_id, D(2026, 9, 10))
    at(D(2027, 9, 9))
    people.erase_departed(w.s)
    assert w.s.get(models.Family, family_id)
    at(D(2027, 9, 10))
    people.erase_departed(w.s)
    assert not w.s.get(models.Family, family_id) and w.events("family.erased") == [{"id": family_id}]
    assert w.s.query(models.Student).count() == 0 and w.s.query(models.Participant).count() == 0


# ---------- found in review ----------

def test_changing_a_students_time_keeps_one_place_and_one_price(school):
    w, e, parts = setup_one(school)
    at(D(2026, 10, 10))
    before = (e.id, e.total_lessons, e.billable_lessons)
    joining.change_place(w.s, e.id, from_date=D(2026, 10, 15), teacher_id=w.boris.id, room_id=w.piano.id,
                         weekday=THU, start=T(16))
    assert (e.id, e.total_lessons, e.billable_lessons) == before and e.status == "active"
    mine = [(x.date, x.teacher_id) for _, x in w.parts(e)]
    assert all(t == w.anna.id for d, t in mine if d < D(2026, 10, 15))
    assert all(t == w.boris.id and d.weekday() == THU for d, t in mine if d >= D(2026, 10, 15))
    assert w.s.query(models.Enrolment).count() == 1
    assert w.events("enrolment.saved")[-1]["teacher_id"] == w.boris.id
    w.enrol(email="new@example.com", child="Novy", starts=D(2026, 10, 20))  # the old time is free again


def test_a_cancellation_marked_after_the_lesson_sends_no_text_message(school):
    w, e, parts = setup_one(school)
    at(D(2026, 9, 1), 19)
    lessons.mark(w.s, w.anna.id, parts[0][0].id, "teacher_cancelled", None)
    assert w.events("lesson.cancelled")[-1]["same_day"] is False


def test_a_place_still_attended_is_not_free(school):
    w = World(school)
    slot = joining.create_group_slot(w.s, w.theory.id, w.t1.id, w.anna.id, w.hall.id, THU, T(16))
    first = joining.offer_group(w.s, w.apply(course=w.theory).id, slot.id)
    joining.accept(w.s, first.id)
    joining.end(w.s, first.id, D(2026, 12, 17))
    assert joining.free_places(w.s, slot) == 2
    at(D(2026, 12, 18))
    assert joining.free_places(w.s, slot) == 3


def test_families_are_told_to_confirm_and_when_a_place_lapses(school):
    w, e, parts = setup_one(school)
    at(D(2027, 1, 5))
    assert code(joining.open_reenrolment, w.s, w.t1.id, w.t2.id, D(2027, 2, 15)) == "bad_dates"
    joining.open_reenrolment(w.s, w.t1.id, w.t2.id, D(2027, 1, 15))
    assert w.events("reenrolment.asked")[0]["date"] == "2027-01-15"
    at(D(2027, 1, 16))
    joining.lapse_unconfirmed(w.s)
    assert w.events("place.lapsed")[0]["family_id"] == fam(w, e)


def test_families_that_simply_stop_or_never_join_are_erased_too(school):
    w, e, parts = setup_one(school)          # term 1 only, never asked on
    never = w.apply(email="x@example.com", child="X")
    joining.withdraw(w.s, never.id)          # withdrawn on 20 August 2026
    waiting = w.apply(email="w@example.com", child="W")
    joining.wait(w.s, waiting.id)
    stays, gone, waits = fam(w, e), never.family_id, waiting.family_id
    at(D(2027, 8, 21))
    people.erase_departed(w.s)
    assert [w.s.get(models.Family, f) is not None for f in (stays, gone, waits)] == [True, False, True]
    at(D(2028, 2, 1))                        # a year after term 1 ended
    people.erase_departed(w.s)
    assert w.s.get(models.Family, stays) is None and w.s.get(models.Family, waits)


def test_a_stranger_using_the_public_form_cannot_stop_erasure(school):
    w, e, parts = setup_one(school)
    family_id = fam(w, e)
    people.mark_left(w.s, family_id, D(2026, 9, 10))
    at(D(2027, 3, 1))
    w.apply(email="jana@example.com", child="Intruder")
    assert w.s.get(models.Family, family_id).left_on == D(2026, 9, 10)
    at(D(2027, 9, 10))
    people.erase_departed(w.s)
    assert w.s.get(models.Family, family_id) is None


def test_a_returning_family_the_office_takes_back_is_kept(school):
    w, e, parts = setup_one(school)
    family_id = fam(w, e)
    people.mark_left(w.s, family_id, D(2026, 9, 10))
    at(D(2027, 3, 1))
    joining.wait(w.s, w.apply(email="jana@example.com").id)
    at(D(2027, 9, 10))
    people.erase_departed(w.s)
    assert w.s.get(models.Family, family_id)


def test_another_teacher_can_take_over_at_the_same_time(school):
    w, e, parts = setup_one(school)
    at(D(2026, 10, 10))
    old = w.parts(e)[-1][1]
    joining.change_place(w.s, e.id, from_date=D(2026, 10, 15), teacher_id=w.boris.id, room_id=old.room_id,
                         weekday=old.date.weekday(), start=old.start)
    after = [x for _, x in w.parts(e) if x.date >= D(2026, 10, 15)]
    assert after and all(x.teacher_id == w.boris.id and x.start == old.start for x in after)


def test_moving_to_another_group_keeps_the_place(school):
    w = World(school)
    first = joining.create_group_slot(w.s, w.theory.id, w.t1.id, w.anna.id, w.hall.id, THU, T(16))
    second = joining.create_group_slot(w.s, w.theory.id, w.t1.id, w.anna.id, w.hall.id, THU, T(18))
    e = joining.offer_group(w.s, w.apply(course=w.theory).id, first.id)
    joining.accept(w.s, e.id)
    total = e.total_lessons
    joining.change_place(w.s, e.id, from_date=D(2026, 10, 1), slot_id=second.id)
    assert e.slot_id == second.id and e.total_lessons == total
    assert all(x.slot_id == (second.id if x.date >= D(2026, 10, 1) else first.id) for _, x in w.parts(e))
