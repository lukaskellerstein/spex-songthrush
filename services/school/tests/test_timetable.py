"""The pure checks of the placement module and the family rules."""

import uuid
from datetime import date, time
from types import SimpleNamespace

import pytest

from app import rules, timetable
from app.timetable import Booking, GroupShape, Needs

DAY = date(2026, 9, 7)
TEACHER, ROOM, STUDENT, MAIN, GARDEN = (uuid.uuid4() for _ in range(5))


def booking(start, end, **changes) -> Booking:
    values = {
        "day": DAY,
        "start": time.fromisoformat(start),
        "end": time.fromisoformat(end),
        "teacher_id": TEACHER,
        "room_id": ROOM,
        "building_id": MAIN,
        "student_id": STUDENT,
        "group_id": None,
        **changes,
    }
    return Booking(**values)


def other(start, end, **changes) -> Booking:
    """Nothing in common with `booking` unless said."""
    strangers = {"teacher_id": uuid.uuid4(), "room_id": uuid.uuid4(), "student_id": None}
    return booking(start, end, **{**strangers, **changes})


NEW = booking("15:00", "15:45")


@pytest.mark.parametrize(
    "start,end,busy",
    [("14:15", "15:00", False), ("15:45", "16:30", False), ("14:30", "15:01", True),
     ("15:44", "16:00", True), ("15:10", "15:20", True), ("14:00", "17:00", True)],
)
def test_overlap_is_half_open(start, end, busy):
    for field, code in (("teacher_id", "teacher_busy"), ("room_id", "room_busy"),
                        ("student_id", "student_busy")):
        found = timetable.clashes(NEW, other(start, end, **{field: getattr(NEW, field)}))
        assert found == ({code} if busy else set()), code


@pytest.mark.parametrize(
    "start,end,busy",
    [("13:00", "14:30", False), ("13:00", "14:31", True), ("15:45", "16:00", True),
     ("16:14", "17:00", True), ("16:15", "17:00", False)],
)
def test_changing_buildings_takes_thirty_minutes(start, end, busy):
    for field, code in (("teacher_id", "teacher_busy"), ("student_id", "student_busy")):
        away = other(start, end, building_id=GARDEN, **{field: getattr(NEW, field)})
        assert timetable.clashes(NEW, away) == ({code} if busy else set()), code


def test_rooms_need_no_time_to_move_and_other_days_never_clash():
    assert timetable.clashes(NEW, other("15:45", "16:00", room_id=ROOM)) == set()
    assert timetable.clashes(NEW, booking("15:00", "15:45", day=date(2026, 9, 14))) == set()


def test_members_of_a_group_share_its_booking_but_a_student_is_there_once():
    group = uuid.uuid4()
    new = booking("15:00", "15:45", group_id=group)
    member = booking("15:00", "15:45", group_id=group, student_id=None)
    assert timetable.clashes(new, member) == set()
    assert timetable.clashes(new, booking("15:00", "15:45", group_id=group)) == {"student_busy"}
    assert timetable.clashes(new, booking("15:00", "15:45", group_id=uuid.uuid4())) == {
        "teacher_busy",
        "room_busy",
        "student_busy",
    }


def test_the_first_clash_is_teacher_then_room_then_student():
    student = other("15:00", "16:00", student_id=STUDENT)
    room = other("15:00", "16:00", room_id=ROOM)
    teacher = other("15:00", "16:00", teacher_id=TEACHER)
    assert timetable.first_clash([NEW], [student, room, teacher]) == "teacher_busy"
    assert timetable.first_clash([NEW], [student, room]) == "room_busy"
    assert timetable.first_clash([NEW], [student]) == "student_busy"
    assert timetable.first_clash([NEW], []) is None


def test_a_trial_joins_only_the_group_with_the_same_course_date_time_teacher_and_room():
    group_id, course = uuid.uuid4(), uuid.uuid4()
    shape = GroupShape(group_id, course, TEACHER, ROOM, time(15), time(15, 45), frozenset({DAY}))
    same = [course, DAY, time(15), time(15, 45), TEACHER, ROOM]
    assert timetable.joined_group([shape], *same) == group_id
    for index, changed in enumerate(
        [uuid.uuid4(), date(2026, 9, 14), time(15, 1), time(16), uuid.uuid4(), uuid.uuid4()]
    ):
        wanted = [*same]
        wanted[index] = changed
        assert timetable.joined_group([shape], *wanted) is None


def test_availability_slots_that_touch_count_as_one():
    slots = [(time(15), time(17)), (time(13), time(15))]
    assert timetable.within_availability(slots, time(14, 30), time(15, 30))
    assert not timetable.within_availability(slots, time(12, 59), time(14))
    assert not timetable.within_availability(slots, time(16), time(17, 1))
    assert not timetable.within_availability([(time(13), time(15)), (time(15, 1), time(17))],
                                             time(14), time(16))


def problem(**changes):
    room = SimpleNamespace(capacity=3, piano=False, grand_piano=False, drum_kit=False)
    values = {
        "needs": Needs("individual", "violin", None),
        "teacher_active": True,
        "teacher_instruments": ["violin"],
        "room": room,
        "hours": {0: (time(13), time(20))},
        "availability": [(time(14), time(18))],
        "weekdays": {0},
        "start": time(15),
        "minutes": 45,
        **changes,
    }
    return timetable.placement_problem(values.pop("needs"), **values)


def test_placement_problems():
    assert problem() is None
    assert problem(teacher_active=False) == "teacher_not_suitable"
    assert problem(teacher_instruments=["piano"]) == "teacher_not_suitable"
    assert problem(needs=Needs("group", None, 3), teacher_instruments=[]) is None
    assert problem(needs=Needs("group", None, 4)) == "room_not_suitable"
    assert problem(needs=Needs("group", None, None)) == "room_not_suitable"
    assert problem(needs=Needs("individual", "drums", None), teacher_instruments=["drums"]) == (
        "room_not_suitable"
    )
    assert problem(start=time(19, 30)) == "outside_hours"
    assert problem(weekdays={1}) == "outside_hours"
    assert problem(start=time(23, 30)) == "outside_hours"  # would end after midnight
    assert problem(start=time(13)) == "outside_availability"


def test_ages():
    born = date(2020, 9, 8)
    assert rules.age_on(born, date(2026, 9, 7)) == 5
    assert rules.age_on(born, date(2026, 9, 8)) == 6
    assert rules.age_on(date(2020, 2, 29), date(2026, 2, 28)) == 5
    assert rules.age_on(date(2020, 2, 29), date(2026, 3, 1)) == 6
    assert rules.age_allowed(4, 4, 6) and rules.age_allowed(6, 4, 6)
    assert not rules.age_allowed(3, 4, 6) and not rules.age_allowed(7, 4, 6)
    assert rules.age_allowed(99, None, None) and rules.age_allowed(99, 4, None)
    today = date(2026, 8, 20)
    assert rules.birth_date_valid(today, today)
    assert not rules.birth_date_valid(date(2026, 8, 21), today)
    assert not rules.birth_date_valid(date(1900, 1, 1), today)


def test_email_target_and_same_child():
    assert rules.normalise_email("  Eva@Home.TEST ") == "eva@home.test"
    assert rules.is_email("eva@home.test")
    for wrong in ("", "eva", "eva@home", "a b@home.test", "a@b.cz\n", "x" * 250 + "@a.cz"):
        assert not rules.is_email(wrong), wrong
    assert rules.one_target("violin", None) and rules.one_target(None, uuid.uuid4())
    assert not rules.one_target(None, None) and not rules.one_target("violin", uuid.uuid4())
    born = date(2019, 1, 1)
    assert rules.same_child("Eliška  Nováková", born, "eliška nováková", born)
    assert not rules.same_child("Eliška", born, "Eliška", date(2019, 1, 2))
    assert not rules.same_child("Eliška", born, "Anna", born)
