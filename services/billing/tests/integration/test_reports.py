import pytest

from common import testing
from tests.shop import Shop

pytestmark = pytest.mark.integration


def test_unpaid_invoices_and_the_sum_owed(client, db):
    shop = Shop(client, db)
    for _ in range(2):
        family, (child,) = shop.family()
        shop.enrol(family, child, shop.piano)
    shop.run()
    office = testing.headers("office")
    report = client.get("/reports/unpaid", headers=office).json()
    invoices = client.get("/invoices", headers=office).json()
    assert len(report["invoices"]) == 2
    assert report["total_owed"] == str(sum(x["total"] for x in invoices))
    assert {"number", "family", "due_on", "owed"} <= set(report["invoices"][0])
    assert client.get("/reports/unpaid", headers=testing.headers("parent")).status_code == 403
