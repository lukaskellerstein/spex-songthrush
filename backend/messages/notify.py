"""Turn "tell this family" into messages, by the family's language and choices."""

from typing import Any

from sqlalchemy.orm import Session

from common import clock
from messages.models import Choice, Family
from messages.templates import render

# What parents may switch off. Invoices, reminders and sign-in links always go.
OPTIONAL = ("offer", "cancellation", "cancellation_sms", "makeup", "reenrolment", "broadcast")


def wants(session: Session, family_id: str, kind: str) -> bool:
    return kind not in OPTIONAL or session.get(Choice, (family_id, kind)) is None


def notify(messenger: Any, public_url: str, session: Session, p: dict[str, Any]) -> None:
    """{family_id, kind, params}: one email to each parent, and a text on the day itself."""
    family = session.get(Family, p["family_id"])
    if family is None:
        raise LookupError("family not known yet")  # delivered again later
    kind, params = p["kind"], {**p["params"], "url": public_url}
    for parent in family.parents:
        message_id = f"{p['_event_id']}-{parent['id']}"
        if wants(session, family.id, kind):
            # The same message and choice, with other words for a family that must pay first.
            unpaid = kind == "reenrolment" and params.get("unpaid")
            template = "reenrolment_unpaid" if unpaid else kind
            subject, body = render(template, family.language, params)
            messenger.send_email(
                session, message_id, parent["email"], kind, subject, body, family.id
            )
        same_day = kind == "cancellation" and params["date"] == str(clock.today())
        if same_day and parent["phone"] and wants(session, family.id, "cancellation_sms"):
            _, text = render("cancellation_sms", family.language, params)
            messenger.send_text(
                session, f"{message_id}-sms", parent["phone"], "cancellation_sms", text,
                family.id,
            )
