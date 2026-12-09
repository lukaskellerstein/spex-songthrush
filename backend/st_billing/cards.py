"""Card payments behind one interface. Only a fake, offline provider exists now."""
from typing import Protocol

from st_common import clock
from st_common.errors import ApiError, not_found

from . import invoicing, payments
from .models import CardSession, Invoice, Payment


class CardProvider(Protocol):
    def checkout_url(self, session_id: str, amount: int, description: str) -> str:
        """Where to send the parent to pay."""

    def refund(self, reference: str, amount: int) -> None:
        """Send money back to the card that paid the session `reference`.
        May be asked again after a failure, so a repeat must not pay twice."""


class FakeCardProvider:
    """Test mode: a page in our own web UI with 'pay' and 'decline' buttons.

    A real provider replaces this class and reports results to `record_result`
    from a signed webhook instead of from the fake page.
    """

    def checkout_url(self, session_id: str, amount: int, description: str) -> str:
        return f"/pay/fake/{session_id}"

    def refund(self, reference: str, amount: int) -> None:
        pass  # test mode: no money moved, none moves back


provider: CardProvider = FakeCardProvider()


def _own_invoice(s, family_id: str, invoice_id: str) -> Invoice:
    invoice = s.get(Invoice, invoice_id)
    if invoice is None or invoice.family_id != family_id:
        raise not_found()
    return invoice


def start(s, family_id: str, invoice_id: str) -> str:
    invoice = _own_invoice(s, family_id, invoice_id)
    amount = invoicing.outstanding(s, invoice)
    if amount <= 0:
        raise ApiError("already_paid")
    session = CardSession(invoice_id=invoice.id, amount=amount)
    s.add(session)
    s.flush()
    return provider.checkout_url(session.id, amount, invoice.number)


def session_info(s, family_id: str, session_id: str) -> tuple[CardSession, Invoice]:
    session = s.get(CardSession, session_id)
    if session is None:
        raise not_found()
    return session, _own_invoice(s, family_id, session.invoice_id)


def record_result(s, session: CardSession, invoice: Invoice, outcome: str) -> None:
    session.status = outcome
    if outcome != "paid":
        return
    # Paid twice (bank meanwhile): keep the money visible for the office to return.
    enough = invoicing.outstanding(s, invoice) == session.amount
    s.add(Payment(source="card", key=f"card-{session.id}", date=clock.today(), amount=f"{session.amount}.00",
                  currency="CZK", vs=invoicing.variable_symbol(invoice), account_name=invoice.family_name,
                  message="card", status="matched" if enough else "unmatched",
                  invoice_id=invoice.id if enough else None))
    if enough:
        payments._settle(s, invoice, clock.today())


def complete(s, family_id: str, session_id: str, outcome: str) -> None:
    invoicing.lock(s)
    session, invoice = session_info(s, family_id, session_id)
    s.refresh(session)
    if session.status != "open":
        raise ApiError("wrong_status")
    if outcome not in ("paid", "declined"):
        raise ApiError("invalid", fields="outcome")
    record_result(s, session, invoice, outcome)
