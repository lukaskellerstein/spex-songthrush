import pytest

from common import clock, testing
from tests.shop import Shop

pytestmark = pytest.mark.integration

OFFICE = testing.headers("office")


def instrument(client, number: str = "H-1", **change) -> str:
    body = {"number": number, "type": "housle", "size": "1/2", "condition": "dobrý"} | change
    answer = client.post("/instruments", json=body, headers=OFFICE)
    assert answer.status_code == 201, answer.text
    return answer.json()["id"]


def rent(client, instrument_id: str, student: str):
    body = {"instrument_id": instrument_id, "student_id": student, "from_day": str(clock.today())}
    return client.post("/rentals", json=body, headers=OFFICE)


def test_rent_and_deposit_once_without_discount(client, db):
    shop = Shop(client, db)
    family, (elder, younger) = shop.family("2014-01-01", "2016-01-01")
    shop.enrol(family, elder, shop.piano)
    shop.enrol(family, younger, shop.violin)
    shop.run()
    # Starting in the middle of a term still costs the full rent.
    assert rent(client, instrument(client), younger).status_code == 201
    shop.run()
    shop.run()
    first, extra = shop.invoices(family)
    assert extra["total"] == 900 + 2000
    assert [(x["kind"], x["amount"]) for x in extra["lines"]] == [("rent", 900), ("deposit", 2000)]
    page = client.get(f"/invoices/{extra['id']}/document?lang=cs", headers=OFFICE).text
    assert "Nájem nástroje" in page and "H-1" in page


def test_a_family_with_only_an_instrument_is_invoiced(client, db):
    shop = Shop(client, db)
    family, (child,) = shop.family()
    rent(client, instrument(client), child)
    shop.run()
    assert shop.invoices(family)[0]["total"] == 2900


def test_rented_or_in_repair_is_refused_and_a_good_return_shows_the_deposit(client, db):
    shop = Shop(client, db)
    family, (child,) = shop.family()
    one, broken = instrument(client), instrument(client, "H-2")
    assert instrument(client, "H-3")
    assert (
        client.post("/instruments", json={"number": "H-1", "type": "x"}, headers=OFFICE).status_code
        == 409
    )
    client.patch(f"/instruments/{broken}", json={"state": "repair"}, headers=OFFICE)
    assert rent(client, broken, child).json()["code"] == "instrument_not_available"
    rental = rent(client, one, child).json()["id"]
    assert rent(client, one, child).json()["code"] == "instrument_not_available"
    patched = client.patch(f"/instruments/{one}", json={"state": "repair"}, headers=OFFICE)
    assert patched.json()["code"] == "instrument_is_rented"
    shop.run()
    back = {"returned_on": str(clock.today()), "condition": "good"}
    assert client.post(f"/rentals/{rental}/return", json=back, headers=OFFICE).is_success
    (shown,) = client.get("/rentals", headers=OFFICE).json()
    assert shown["deposit_to_repay"] == 2000
    done = client.post(f"/rentals/{rental}/deposit-repaid", headers=OFFICE).json()
    assert done["deposit_to_repay"] == 0 and done["deposit_repaid_on"] == str(clock.today())
    assert rent(client, one, child).status_code == 201
