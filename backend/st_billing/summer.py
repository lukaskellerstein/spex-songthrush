"""Card money for the summer course: paid when booked, with no invoice.

The school decides who has a place and when money goes back; here it only moves.
"""
import logging
from datetime import datetime

from sqlalchemy import delete, select

from st_common import clock
from st_common.errors import ApiError, not_found
from st_common.events import emit

from . import cards
from .models import SummerPayment

log = logging.getLogger("summer")
PREFIX = "summer-"  # of a card session, to tell it from one that pays an invoice


def _get(s, booking_id: str) -> SummerPayment:
    p = s.get(SummerPayment, booking_id, with_for_update=True)
    if p is None:
        raise not_found()
    return p


def _by_session(s, session_id: str) -> SummerPayment:
    if not session_id.startswith(PREFIX):
        raise not_found()
    return _get(s, session_id.removeprefix(PREFIX))


def _status(p: SummerPayment) -> str:
    if p.status in ("open", "declined") and clock.now() >= p.expires:
        return "expired"
    return p.status


def asked(s, payload: dict) -> None:
    p = s.get(SummerPayment, payload["booking_id"])
    if p is None:
        p = SummerPayment(booking_id=payload["booking_id"], status="open")
        s.add(p)
    elif p.status not in ("open", "declined"):
        return
    p.family_id, p.family_name = payload["family_id"], payload["family_name"]
    p.email, p.amount = payload["email"], payload["amount"]
    p.status, p.expires = "open", datetime.fromisoformat(payload["expires"])


def start(s, booking_id: str) -> str:
    p = _get(s, booking_id)
    return cards.provider.checkout_url(PREFIX + p.booking_id, p.amount, "summer course")


def _fake_only() -> None:
    """The test payment page believes whoever calls it. A real provider has none."""
    if not isinstance(cards.provider, cards.FakeCardProvider):
        raise not_found()


def info(s, session_id: str) -> dict:
    _fake_only()
    p = _by_session(s, session_id)
    return {"amount": p.amount, "status": _status(p)}


def captured(s, booking_id: str) -> None:
    """The provider has the money. Record it however late it is: the school then gives
    a place or asks for it to be returned. A real provider's webhook calls this."""
    p = _get(s, booking_id)
    if p.status not in ("open", "declined"):
        cards.provider.refund(PREFIX + p.booking_id, p.amount)  # paid a second time
        return
    p.status, p.paid_on = "paid", clock.today()
    emit(s, "summer.paid", {"booking_id": p.booking_id})


def complete(s, session_id: str, outcome: str) -> None:
    """The fake page. Unlike a late webhook, it can still refuse before taking money."""
    _fake_only()
    p = _by_session(s, session_id)
    if _status(p) == "expired":
        raise ApiError("too_late")
    if p.status not in ("open", "declined"):
        raise ApiError("wrong_status")
    if outcome not in ("paid", "declined"):
        raise ApiError("invalid", fields="outcome")
    if outcome == "paid":
        captured(s, p.booking_id)
    else:
        p.status = outcome


def refund(s, payload: dict) -> None:
    """Only note it here: a provider that does not answer must not hold up other events."""
    p = s.get(SummerPayment, payload["booking_id"], with_for_update=True)
    if p is not None and p.status == "paid":
        p.status = "returning"


def send_refunds(db) -> int:
    """Ask the provider, one transaction each; what fails is tried again. Returns how many did."""
    failed = 0
    with db.session() as s:
        waiting = list(s.scalars(select(SummerPayment.booking_id).where(SummerPayment.status == "returning")))
    for booking_id in waiting:
        try:
            with db.session() as s:
                p = _get(s, booking_id)
                if p.status == "returning":
                    cards.provider.refund(PREFIX + p.booking_id, p.amount)
                    p.status, p.refunded_on = "refunded", clock.today()
        except Exception:
            failed += 1
            log.exception("money of booking %s not returned yet", booking_id)
    return failed


def erase(s, family_id: str) -> None:
    """Records of money taken stay, as invoices do; unpaid attempts go."""
    s.execute(delete(SummerPayment).where(SummerPayment.family_id == family_id, SummerPayment.paid_on.is_(None)))
