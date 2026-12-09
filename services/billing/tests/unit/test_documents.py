"""The invoice document says what the line was charged at, and old invoices keep saying 10 %."""

from datetime import date
from html import escape
from types import SimpleNamespace

import pytest

from app.domain.documents import render

pytestmark = pytest.mark.unit

SCHOOL = {"name": "Škola", "address": "Ulice 1", "company_id": "1", "bank_account": "1/0100"}


def invoice(*lines) -> SimpleNamespace:
    return SimpleNamespace(
        number="2026-0001",
        issued_on=date(2026, 8, 18),
        due_on=date(2026, 9, 1),
        total=sum(line["amount"] for line in lines),
        snapshot={
            "school": SCHOOL,
            "family": ["Rodič"],
            "term": "2026/27 / 1",
            "lines": list(lines),
        },
    )


def course(**more) -> dict:
    return {
        "kind": "course",
        "amount": 4860,
        "student": "Dítě",
        "course_cs": "Housle",
        "course_en": "Violin",
        "lessons": 20,
        "of": 20,
        "discounted": True,
    } | more


def page(inv, language="cs") -> str:
    return render(inv, language, lambda number: number.replace("-", ""), escape)


def test_an_invoice_sent_before_the_change_has_no_percent_and_still_says_ten():
    old = invoice(course())
    assert "Kurzovné: Dítě, Housle (20/20 lekcí, sourozenecká sleva 10 %)" in page(old)
    assert "Course fee: Dítě, Violin (20/20 lessons, 10 % sibling discount)" in page(old, "en")


def test_a_line_with_a_percent_says_that_percent_in_both_languages():
    new = invoice(course(amount=4590, percent=15))
    assert "sourozenecká sleva 15 %" in page(new)
    assert "15 % sibling discount" in page(new, "en")


def test_a_full_price_line_says_nothing_about_a_discount():
    full = invoice(course(discounted=False, percent=0, amount=7800))
    assert "sleva" not in page(full) and "discount" not in page(full, "en")


def test_a_discounted_rent_line_says_so_and_an_old_rent_line_does_not():
    rent = {"kind": "rent", "amount": 765, "instrument": "housle 1/2 (H-1)"}
    new = invoice(rent | {"discounted": True, "percent": 15})
    assert "Nájem nástroje: housle 1/2 (H-1) (sourozenecká sleva 15 %)" in page(new)
    assert "Instrument rent: housle 1/2 (H-1) (15 % sibling discount)" in page(new, "en")
    old = invoice(rent | {"amount": 900})
    assert "sleva" not in page(old)
    assert "Nájem nástroje: housle 1/2 (H-1)</td>" in page(old)


def test_the_rent_adjustment_has_a_text_in_both_languages():
    line = {"kind": "rent_adjustment", "amount": -135, "instrument": "H-1"}
    assert "Úprava nájmu nástroje: H-1" in page(invoice(line))
    assert "Instrument rent adjustment: H-1" in page(invoice(line), "en")
