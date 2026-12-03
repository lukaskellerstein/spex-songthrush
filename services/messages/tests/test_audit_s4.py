"""Audit suspicion S4: an invoice that money back covers whole mails no way to pay."""

import pytest

from .test_events import invoice


@pytest.mark.parametrize(
    "language,nothing,absent",
    [
        ("cs", "Nic neplatíte", ["Splatnost", "Číslo účtu", "Variabilní symbol", "kartou"]),
        ("en", "There is nothing to pay", ["Due date", "Account:", "Variable symbol", "card"]),
    ],
)
def test_s4_a_zero_invoice_says_there_is_nothing_to_pay(world, language, nothing, absent):
    world.event("billing.invoice_issued", invoice(world.family(language=language), total=0))
    world.send()
    body = world.emails()[0].get_content()
    assert nothing in body
    for words in [*absent, "1000000001/0100", "20260007"]:
        assert words not in body, words
