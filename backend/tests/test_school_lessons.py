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
