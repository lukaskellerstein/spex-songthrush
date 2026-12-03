"""Audit suspicion S2: a family that leaves and returns within a term.

What it owes by D7, D8, A4 and A6: every lesson it had a place for at term price / lessons
(rounded down per line), nothing invoiced is given back, and 10 % off every child but the
one with the highest course total. Term 1 here has 19 lessons.
"""

from .test_instruments import lines


def leave(office, enrolments, had: int) -> None:
    """The family is marked left after `had` lessons of each place."""
    for enrolment in enrolments:
        office.change(enrolment, status="ended", end_date="2026-10-06", lessons_billable=had)


def courses(invoice) -> list[tuple]:
    return sorted(lines(invoice))


def two_places(office) -> tuple[str, list[str]]:
    """Child 1: violin 7800 and theory 2900; child 2: piano 5400."""
    family = office.family(1)
    return family, [
        office.enrol(family, 1, "violin", 7800),
        office.enrol(family, 1, "theory", 2900),
        office.enrol(family, 2, "piano", 5400),
    ]


def test_s2_after_the_invoice_the_new_place_is_charged_for_its_lessons(office):
    family = office.family(1)
    first = office.enrol(family, 1, "violin", 7800)
    assert office.issued()["total"] == 7800
    leave(office, [first], 5)
    assert office.preview()["families"] == []  # nothing is given back (A6)
    office.enrol(family, 1, "violin", 7800, billable=10)
    assert courses(office.issued()) == [("course", "Dítě 1", 4105)]


def test_s2_after_the_invoice_the_sibling_who_returns_keeps_the_discount(office):
    family, places = two_places(office)
    assert office.issued()["total"] == 15560
    leave(office, places, 5)
    office.enrol(family, 2, "piano", 5400, billable=10)
    # 5400 * 10 // 19 = 2842, less 10 % of it.
    assert courses(office.issued()) == [
        ("course", "Dítě 2", 2842),
        ("discount", "Dítě 2", -285),
    ]


def test_s2_after_the_invoice_the_discount_moves_to_the_child_who_now_pays_less(office):
    family, places = two_places(office)
    office.issued()
    leave(office, places, 5)
    office.enrol(family, 2, "cello", 10200, billable=14)  # 7515
    new = office.issued()
    assert courses(new) == [
        ("course", "Dítě 2", 7515),
        ("discount", "Dítě 1", -1070),
        ("discount", "Dítě 2", 540),
    ]
    # Both invoices together: child 2 (12915) in full, child 1 (10700) less 10 %.
    assert 15560 + new["total"] == 12915 + 10700 - 1070


def test_s2_before_the_invoice_both_the_lessons_had_and_those_left_are_charged(office):
    family = office.family(1)
    first = office.enrol(family, 1, "violin", 7800)
    leave(office, [first], 5)
    office.enrol(family, 1, "violin", 7800, billable=10)
    # 7800 * 5 // 19 = 2052 and 7800 * 10 // 19 = 4105.
    assert courses(office.issued()) == [
        ("course", "Dítě 1", 2052),
        ("course", "Dítě 1", 4105),
    ]


def test_s2_before_the_invoice_with_a_sibling(office):
    family, places = two_places(office)
    leave(office, places, 5)  # 2052, 763 and 1421
    office.enrol(family, 1, "violin", 7800, billable=10)  # 4105
    office.enrol(family, 2, "piano", 5400, billable=10)  # 2842
    invoice = office.issued()
    assert sorted(line["amount"] for line in invoice["lines"] if line["kind"] == "course") == [
        763,
        1421,
        2052,
        2842,
        4105,
    ]
    # Child 1 (6920) in full; child 2 (4263) less 143 and 285.
    assert ("discount", "Dítě 2", -428) in lines(invoice)
    assert invoice["total"] == 6920 + 4263 - 428
