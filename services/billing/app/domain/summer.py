"""Card payments and refunds for summer places. No invoice, number or family credit is ever
involved (specs/003-summer-course, FR-016)."""

import uuid
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.card import CardProvider
from app.db.models import SummerPayment, SummerRefund, shared
from app.domain import journal
from common import clock, events
from common.models import new_id
from common.web import conflict

# A paid place the school has not confirmed by now is shown to the office.
CONFIRMED_WITHIN = timedelta(minutes=15)
SYSTEM = "system"


def refund_of(session: Session, payment_id: uuid.UUID) -> SummerRefund | None:
    return session.scalar(select(SummerRefund).where(SummerRefund.payment_id == payment_id))


def _record(session: Session, who: str, what: str, payment: SummerPayment, state: str) -> None:
    shared.record(session, who, what, payment.id, None, {"amount": payment.amount, "state": state})


def paid_data(payment: SummerPayment) -> dict[str, Any]:
    assert payment.paid_at
    return {
        "booking_id": str(payment.booking_id),
        "payment_id": str(payment.id),
        "course_id": str(payment.course_id),
        "family_id": str(payment.family_id),
        "amount": payment.amount,
        "paid_at": payment.paid_at.isoformat(),
        "snapshot": payment.snapshot,
    }


def refunded_data(payment: SummerPayment, refund: SummerRefund) -> dict[str, Any]:
    return {
        "booking_id": str(payment.booking_id),
        "payment_id": str(payment.id),
        "course_id": str(payment.course_id),
        "reason": refund.reason,
    }


def refresh(session: Session, cards: CardProvider, payment: SummerPayment, who: str) -> None:
    """Believes only the provider, never what the browser says on return."""
    session.refresh(payment, with_for_update=True)
    if payment.state != "started":
        return
    payment.state = cards.status(session, payment.provider_ref)
    if payment.state == "started":
        return
    _record(session, who, "summer_payment", payment, payment.state)
    if payment.state == "succeeded":
        payment.paid_at = cards.paid_at(session, payment.provider_ref) or clock.now()
        journal.summer(session, payment, None)
        events.publish(session, shared, "summer_paid", paid_data(payment))
    else:
        events.publish(
            session,
            shared,
            "summer_payment_failed",
            {"booking_id": payment.booking_id, "payment_id": payment.id},
        )


def start(
    session: Session,
    cards: CardProvider,
    booking_id: uuid.UUID,
    family_id: uuid.UUID,
    hold: dict[str, Any],
    language: str,
    return_url: str,
    who: str,
) -> tuple[SummerPayment, str]:
    """`hold` is the school's word on the place being paid for."""
    earlier = select(SummerPayment).where(SummerPayment.booking_id == booking_id)
    for payment in session.scalars(earlier):
        refresh(session, cards, payment, who)
        if payment.state == "succeeded" and refund_of(session, payment.id) is None:
            raise conflict("already_paid")
    snapshot = hold["snapshot"]
    name = snapshot["name_en"] if language == "en" else snapshot["name_cs"]
    ident = new_id()
    # Coming back, the page asks how this payment ended.
    ref, url = cards.start(
        session,
        f"{name}: {snapshot['child']}",
        hold["amount"],
        language,
        f"{return_url}?payment={ident}",
    )
    payment = SummerPayment(
        id=ident,
        booking_id=booking_id,
        course_id=uuid.UUID(hold["course_id"]),
        family_id=family_id,
        amount=hold["amount"],
        provider_ref=ref,
        state="started",
        created_at=clock.now(),
        snapshot=snapshot,
    )
    session.add(payment)
    session.flush()
    return payment, url


def request_refund(
    session: Session, payment: SummerPayment, reason: str, who: str
) -> SummerRefund | None:
    """One refund for one payment, however often it is asked for."""
    session.refresh(payment, with_for_update=True)
    if payment.state != "succeeded":
        return None
    found = refund_of(session, payment.id)
    if found:
        return found
    refund = SummerRefund(payment_id=payment.id, reason=reason, requested_by=who, state="due")
    session.add(refund)
    session.flush()
    _record(session, who, "summer_refund", payment, "due")
    journal.summer(session, payment, refund)
    return refund


def _finish(session: Session, refund: SummerRefund, state: str, who: str) -> None:
    payment = session.get(SummerPayment, refund.payment_id)
    assert payment
    refund.state = state
    if state in ("done", "by_hand"):
        refund.done_at = clock.now()
    _record(session, who, "summer_refund", payment, state)
    journal.summer(session, payment, refund)
    if refund.done_at:
        events.publish(session, shared, "summer_refunded", refunded_data(payment, refund))


def run_refund(session: Session, cards: CardProvider, refund_id: uuid.UUID) -> None:
    """The payment's id is the provider's key, so asking twice pays out once (research S4)."""
    refund = session.get(SummerRefund, refund_id, with_for_update=True)
    if refund is None or refund.state != "due":
        return
    payment = session.get(SummerPayment, refund.payment_id)
    assert payment
    answer = cards.refund(session, str(payment.id), payment.provider_ref, payment.amount)
    refund.attempts += 1
    _finish(session, refund, "done" if answer == "succeeded" else "failed", SYSTEM)


def retry(session: Session, refund: SummerRefund, who: str) -> None:
    session.refresh(refund, with_for_update=True)
    if refund.state != "failed":
        raise conflict("refund_not_failed")
    _finish(session, refund, "due", who)


def repaid_by_hand(session: Session, refund: SummerRefund, note: str, who: str) -> None:
    session.refresh(refund, with_for_update=True)
    if refund.state != "failed":
        raise conflict("refund_not_failed")
    refund.note = note
    _finish(session, refund, "by_hand", who)


def paid_before(
    session: Session, cards: CardProvider, course_id: uuid.UUID, instant: datetime
) -> list[dict[str, Any]]:
    """What was paid by then and is not going back, asking the provider about the unfinished."""
    query = select(SummerPayment).where(SummerPayment.course_id == course_id)
    found = []
    for payment in session.scalars(query.order_by(SummerPayment.created_at)).all():
        if payment.state == "started":
            refresh(session, cards, payment, SYSTEM)
        if (
            payment.state == "succeeded"
            and payment.paid_at
            and payment.paid_at <= instant
            and refund_of(session, payment.id) is None
        ):
            found.append(paid_data(payment))
    return found


def _line(payment: SummerPayment, refund: SummerRefund | None) -> dict[str, Any]:
    keys = ("child", "contact_name", "email", "phone", "name_cs", "first_day")
    return {
        "payment_id": payment.id,
        "booking_id": payment.booking_id,
        "amount": payment.amount,
        "paid_at": payment.paid_at,
        **{k: payment.snapshot.get(k, "") for k in keys},
        "refund_id": refund.id if refund else None,
        "refund_state": refund.state if refund else None,
        "refund_reason": refund.reason if refund else None,
        "note": refund.note if refund else "",
    }


def money(session: Session, course_id: uuid.UUID) -> list[dict[str, Any]]:
    query = (
        select(SummerPayment, SummerRefund)
        .outerjoin(SummerRefund, SummerRefund.payment_id == SummerPayment.id)
        .where(SummerPayment.course_id == course_id, SummerPayment.state == "succeeded")
        .order_by(SummerPayment.paid_at)
    )
    return [_line(p, r) for p, r in session.execute(query)]


def attention(session: Session) -> dict[str, list[dict[str, Any]]]:
    """What the office has to sort out: refunds that failed, and money with no place."""
    joined = select(SummerPayment, SummerRefund).outerjoin(
        SummerRefund, SummerRefund.payment_id == SummerPayment.id
    )
    failed = joined.where(SummerRefund.state == "failed")
    unplaced = joined.where(
        SummerPayment.state == "succeeded",
        SummerPayment.confirmed_at.is_(None),
        SummerRefund.id.is_(None),
        SummerPayment.paid_at <= clock.now() - CONFIRMED_WITHIN,
    )
    return {
        "failed_refunds": [_line(p, r) for p, r in session.execute(failed)],
        "paid_without_place": [_line(p, r) for p, r in session.execute(unplaced)],
    }
