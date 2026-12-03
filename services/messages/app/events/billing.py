"""Invoice and reminder emails. They cannot be turned off (FR-039)."""

from collections.abc import Callable
from datetime import date

from sqlalchemy.orm import Session

from app.domain import families
from app.domain.templates import render
from common.events import Event

Handler = Callable[[Session, Event], None]


def _send(session: Session, event: Event, topic: str, amount: str, link: str) -> None:
    data = event.data
    family = families.contacts_of(session, data["family_id"])
    due = date.fromisoformat(data["due_on"])
    values = {
        "number": data["number"],
        "total": amount,
        "due": f"{due.day}. {due.month}. {due.year}",
        "symbol": data["variable_symbol"],
        "link": link,
    }
    subject, body = render(topic, family.language, values)
    families.email(session, family, topic, f"{topic}-{data['number']}", subject, body)


def handlers(public_url: str) -> tuple[Handler, Handler]:
    link = f"{public_url}/invoices"

    def invoice_issued(session: Session, event: Event) -> None:
        _send(session, event, "invoice", str(event.data["total"]), link)

    def payment_reminder_due(session: Session, event: Event) -> None:
        _send(session, event, "reminder", event.data["amount"], link)

    return invoice_issued, payment_reminder_due
