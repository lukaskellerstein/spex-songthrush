import pytest

from app.adapters.card import FakeCardProvider
from app.db.models import FakeCard

pytestmark = pytest.mark.integration


def paid_card(session, **change) -> str:
    cards = FakeCardProvider()
    ref, _ = cards.start(session, "léto", 3000, "cs", "http://x/summer")
    card = session.get(FakeCard, ref)
    card.state = "succeeded"
    for name, value in change.items():
        setattr(card, name, value)
    return ref


def test_one_key_pays_out_once(db):
    cards = FakeCardProvider()
    with db.transaction() as session:
        ref = paid_card(session)
        assert cards.refund(session, "a", ref, 3000) == "succeeded"
        assert cards.refund(session, "a", ref, 3000) == "succeeded"
        assert session.get(FakeCard, ref).refunded_key == "a"
        assert cards.refund(session, "b", ref, 3000) == "failed"


def test_what_cannot_be_refunded(db):
    cards = FakeCardProvider()
    with db.transaction() as session:
        assert cards.refund(session, "a", paid_card(session, state="started"), 3000) == "failed"
        assert cards.refund(session, "a", paid_card(session), 2999) == "failed"
        assert cards.refund(session, "a", "unknown", 3000) == "failed"


def test_a_card_set_to_fail_fails_once(db):
    cards = FakeCardProvider()
    with db.transaction() as session:
        ref = paid_card(session, refund_fails=True)
        assert cards.refund(session, "a", ref, 3000) == "failed"
        assert cards.refund(session, "a", ref, 3000) == "succeeded"
