"""SC-005: at least 90 % of correct payments are matched, and every other row is listed."""

import random

import pytest

from common import testing
from tests.shop import Shop

pytestmark = pytest.mark.integration


def test_correct_payments_match_and_all_others_are_listed(client, db):
    shop = Shop(client, db)
    for _ in range(60):
        family, (child,) = shop.family()
        shop.enrol(family, child, shop.piano)
    shop.run()
    office = testing.headers("office")
    invoices = client.get("/invoices", headers=office).json()
    assert len(invoices) == 60
    random_ = random.Random(5)
    random_.shuffle(invoices)
    correct, wrong = invoices[:48], invoices[48:]
    rows = []
    for n, invoice in enumerate(correct):
        # The ways a right payment arrives: leading zeros, decimals, any name and message.
        symbol = ("00" if n % 3 == 0 else "") + invoice["variable_symbol"]
        amount = f"{invoice['total']}.00" if n % 2 else str(invoice["total"])
        rows.append(f"{amount};CZK;{symbol};Plátce {n};za hudebku")
    for n, invoice in enumerate(wrong):
        symbol, total = invoice["variable_symbol"], invoice["total"]
        rows.append(
            [
                f"{total - 100};CZK;{symbol};W{n};",
                f"{total};CZK;;W{n};chybí symbol",
                f"{total};CZK;999999{n};W{n};",
                f"{total};EUR;{symbol};W{n};",
            ][n % 4]
        )
    # And one paid twice.
    rows.append(f"{correct[0]['total']};CZK;{correct[0]['variable_symbol']};Podruhé;")
    random_.shuffle(rows)
    counts = shop.statement(*rows)
    paid = {x["id"] for x in client.get("/invoices", headers=office).json() if x["state"] == "paid"}
    assert len(paid & {x["id"] for x in correct}) >= 0.9 * len(correct)
    assert not paid & {x["id"] for x in wrong}
    listed = client.get("/statement-rows", headers=office).json()
    assert counts["matched"] + len(listed) == len(rows)
    assert len(listed) == len(wrong) + 1
