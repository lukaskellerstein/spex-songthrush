"""The family discount never reaches the summer course (spec 004, FR-011)."""

import pytest
from sqlalchemy import select

from app.db.models import SummerPayment
from tests.stall import Stall

pytestmark = pytest.mark.integration


def test_two_children_of_one_family_pay_the_same_price_for_the_summer_course(
    client, db, monkeypatch
):
    stall = Stall(client, db, monkeypatch)
    family, headers = stall.parent()
    for _ in range(2):
        _, started = stall.start(headers)
        stall.press(started, headers)
    with db.transaction() as session:
        amounts = list(session.scalars(select(SummerPayment.amount)))
    assert amounts == [3000, 3000]
