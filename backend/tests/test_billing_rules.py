from decimal import Decimal

import pytest

from billing_app import bank, money
from st_common.errors import AppError


def test_late_starter_pays_the_lessons_left_rounded_down():
    assert money.course_charge(5400, 19, 19) == 5400
    assert money.course_charge(5400, 7, 19) == 1989  # 1989.47
    assert money.course_charge(5400, 0, 19) == 0
    assert money.lesson_value(7800, 19) == 410  # 410.53


def test_second_child_discount_goes_to_all_but_the_highest():
    assert money.sibling_discounts({"a": 5400}) == {}
    assert money.sibling_discounts({"a": 5400, "b": 10200, "c": 2900}) == {"a": 540, "c": 290}
    # What is paid rounds down, so the discount rounds up.
    assert money.sibling_discounts({"a": 9000, "b": 1989}) == {"b": 199}
    assert len(money.sibling_discounts({"a": 5400, "b": 5400})) == 1


def test_family_discount_rule_follows_the_term_start():
    from datetime import date
    assert money.sibling_rule(date(2026, 9, 1)) == (10, ("course",))
    assert money.sibling_rule(date(2027, 1, 31)) == (10, ("course",))
    assert money.sibling_rule(date(2027, 2, 1)) == (15, ("course", "rent"))
    assert money.sibling_discounts({"a": 5400, "b": 10200, "c": 2900}, 15) == {"a": 810, "c": 435}


def test_pay_rounds_down():
    assert money.teacher_pay(45, 0, 430, 500) == 322
    assert money.teacher_pay(90, 60, 400, 500) == 1100


def test_variable_symbol():
    assert money.variable_symbol("2026-0012") == "20260012"


FILE = b"""date;amount;currency;variable_symbol;account_name;message
2026-09-03;7800.00;CZK;20260012;Novakova Jana;Songthrush Eliska
2026-09-04;5400.00;CZK;;Petr Dvorak;skola hudby
"""


def test_the_bank_file_of_the_idea():
    first, second = bank.parse(FILE)
    assert (first.amount, first.variable_symbol) == (Decimal("7800.00"), "20260012")
    assert second.variable_symbol == "" and first.key != second.key


def test_equal_rows_are_two_payments_and_keys_are_stable():
    line = b"2026-09-03;100.00;CZK;1;A;m\n"
    header = FILE.split(b"\n")[0] + b"\n"
    keys = [r.key for r in bank.parse(header + line + line)]
    assert len(set(keys)) == 2
    assert bank.parse(header + line)[0].key == keys[0]


def test_czech_encoding_and_decimal_comma():
    content = FILE.split(b"\n")[0] + "\n2026-09-03;7 800,00;CZK;1;Žofie Řezníčková;škola\n".encode("cp1250")
    row = bank.parse(content)[0]
    assert row.amount == Decimal("7800.00") and row.account_name == "Žofie Řezníčková"


@pytest.mark.parametrize("content,code", [
    (b"a;b\n", "bank_file_header"),
    (FILE + b"2026-13-01;1;CZK;1;a;b\n", "bank_file_line"),
    (FILE + b"2026-09-01;abc;CZK;1;a;b\n", "bank_file_line"),
])
def test_a_bad_file_is_rejected_whole(content, code):
    with pytest.raises(AppError) as error:
        bank.parse(content)
    assert error.value.code == code


def test_only_right_symbol_and_full_amount_pays():
    full = Decimal("7800.00")
    assert bank.refusal("CZK", "20260012", full, 7800, "issued") is None
    assert bank.refusal("CZK", "", full, None, None) == "no_symbol"
    assert bank.refusal("CZK", "99", full, None, None) == "unknown_symbol"
    assert bank.refusal("CZK", "20260012", Decimal("7000"), 7800, "issued") == "wrong_amount"
    assert bank.refusal("CZK", "20260012", Decimal("7800.50"), 7800, "issued") == "wrong_amount"
    assert bank.refusal("EUR", "20260012", full, 7800, "issued") == "currency"
    assert bank.refusal("CZK", "20260012", full, 7800, "paid") == "already_paid"
