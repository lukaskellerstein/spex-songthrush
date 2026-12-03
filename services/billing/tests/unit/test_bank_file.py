"""Every rule of contracts/bank-statement.md."""

from datetime import date
from decimal import Decimal

import pytest

from app.domain import bank

pytestmark = pytest.mark.unit

HEADER = "date;amount;currency;variable_symbol;account_name;message\n"
EXAMPLE = (
    HEADER
    + "2026-09-03;7800.00;CZK;20260012;Novakova Jana;Songthrush Eliska\n"
    + "2026-09-04;5400.00;CZK;;Petr Dvorak;skola hudby\n"
)


def test_the_example_with_and_without_a_byte_order_mark():
    for content in (EXAMPLE.encode(), EXAMPLE.encode("utf-8-sig")):
        rows, ignored = bank.parse(content)
        assert ignored == 0
        assert rows[0].day == date(2026, 9, 3)
        assert rows[0].amount == Decimal("7800.00")
        assert (rows[0].symbol, rows[1].symbol) == ("20260012", "")


@pytest.mark.parametrize(
    "bad",
    [
        "3.9.2026;1.00;CZK;;a;b",
        "2026-09-03;1,00;CZK;;a;b",
        "2026-09-03;1.005;CZK;;a;b",
        "2026-09-03;abc;CZK;;a;b",
        "2026-09-03;1.00;CZK;;a",
        "2026-09-03;NaN;CZK;;a;b",
        "2026-02-30;1.00;CZK;;a;b",
    ],
)
def test_one_unreadable_line_refuses_the_file_naming_it(bad):
    with pytest.raises(bank.BadFile) as error:
        bank.parse((EXAMPLE + bad + "\n").encode())
    assert error.value.line == 4


def test_the_header_and_the_encoding_must_be_right():
    for content in (b"date;amount\n", "příklad".encode("cp1250"), b""):
        with pytest.raises(bank.BadFile):
            bank.parse(content)


def test_outgoing_money_is_ignored_and_counted():
    rows, ignored = bank.parse(
        (EXAMPLE + "2026-09-05;-200.00;CZK;;x;y\n2026-09-05;0;CZK;;x;y\n").encode()
    )
    assert (len(rows), ignored) == (2, 2)


def test_identical_rows_are_counted():
    rows, _ = bank.parse((EXAMPLE + EXAMPLE.splitlines()[1] + "\n").encode())
    assert [occurrence for _, occurrence in bank.numbered(rows)] == [1, 1, 2]


@pytest.mark.parametrize(
    ("symbol", "amount", "currency", "reason"),
    [
        ("20260012", "7800", "CZK", None),
        ("0020260012", "7800.00", "CZK", None),
        ("20260012", "7800", "EUR", "wrong_currency"),
        ("", "7800", "CZK", "no_symbol"),
        ("20269999", "7800", "CZK", "unknown_symbol"),
        ("20260012", "7799.99", "CZK", "wrong_amount"),
        ("20260013", "100", "CZK", "already_paid"),
    ],
)
def test_matching(symbol, amount, currency, reason):
    row = bank.Row(date(2026, 9, 3), Decimal(amount), currency, symbol, "", "")
    invoices = {"20260012": Decimal(7800), "20260013": Decimal(0)}
    assert bank.reason(row, invoices) == reason
