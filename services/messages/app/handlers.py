"""Events messages listens to: they update the projections and queue messages.

Nothing is sent from here (see `delivery`). Whether a family wants a message is decided
now, when it is queued (PRD A21). Whatever concerns an erased family is dropped.
"""

import uuid
from datetime import date, datetime

from sqlalchemy.orm import Session

from songthrush_common import clock, erasure
from songthrush_common.consumer import Subscription
from songthrush_common.events import Envelope

from . import choices, delivery, privacy, rules
from .email import EmailSender
from .models import Contact, Enrolment, Teacher
from .sms import SmsSender


class ContactMissing(Exception):
    """The family's contact has not arrived yet: the event is retried until it has."""


def _newer(session: Session, model, key: uuid.UUID, column: str, version: int):
    """The row to write, new or older than `version`; None for an old or repeated event."""
    row = session.get(model, key, with_for_update=True)
    if row is None:
        row = model(**{column: key})
        session.add(row)
    elif version <= row.version:
        return None
    row.version = version
    return row


def family_changed(session: Session, envelope: Envelope) -> None:
    """A newer version of the family wins; older and repeated ones are ignored."""
    data = envelope.data
    if erasure.erased(session, data["family_id"]):
        return
    contact = _newer(
        session, Contact, uuid.UUID(data["family_id"]), "family_id", int(data["version"])
    )
    if contact is None:
        return
    contact.email = data["email"]
    contact.name = data.get("parent_name") or data["name"]
    contact.language = data["language"]
    contact.phone = data.get("phone") or ""
    contact.family_name = data.get("name") or ""
    contact.status = data.get("status") or "active"


def enrolment_changed(session: Session, envelope: Envelope) -> None:
    data = envelope.data
    if erasure.erased(session, data["family_id"]):
        return
    enrolment = _newer(
        session,
        Enrolment,
        uuid.UUID(data["enrolment_id"]),
        "enrolment_id",
        int(data["version"]),
    )
    if enrolment is None:
        return
    for name in ("family_id", "teacher_id", "course_id"):
        setattr(enrolment, name, uuid.UUID(data[name]))
    # Missing in events sent before this field existed.
    enrolment.course_name_cs = data.get("course_name_cs") or data["course_name"]
    enrolment.term_end = date.fromisoformat(data["term_end"])
    enrolment.status = data["status"]
    enrolment.instrument = data.get("instrument")  # individual lessons only


def account_changed(session: Session, envelope: Envelope) -> None:
    data = envelope.data
    if data["role"] != "teacher":
        return
    teacher = _newer(session, Teacher, uuid.UUID(data["account_id"]), "id", int(data["version"]))
    if teacher is not None:
        teacher.name = data["name"]


def _contact(session: Session, family_id: str) -> Contact:
    contact = session.get(Contact, uuid.UUID(family_id))
    if contact is None:
        raise ContactMissing
    return contact


def _email(
    session: Session,
    envelope: Envelope,
    contact: Contact,
    kind: str,
    text: tuple[str, str],
) -> None:
    """Queue an email to the family, unless it switched this kind off."""
    if not rules.wanted("email", kind, choices.switched_off(session, contact.family_id)):
        return
    subject, body = text
    delivery.queue(
        session,
        source_id=envelope.id,
        channel="email",
        kind=kind,
        family_id=contact.family_id,
        to_name=contact.name,
        to_address=contact.email,
        subject=subject,
        body=body,
        created_at=envelope.occurred_at,
    )


def _sms(
    session: Session,
    envelope: Envelope,
    contact: Contact,
    kind: str,
    body: str,
    expires_at: datetime,
) -> None:
    """Queue a text message, unless there is no number or it switched this kind off.
    Unsent at `expires_at`, it is given up."""
    number = " ".join(contact.phone.split())
    if not number:
        return
    if not rules.wanted("sms", kind, choices.switched_off(session, contact.family_id)):
        return
    delivery.queue(
        session,
        source_id=envelope.id,
        channel="sms",
        kind=kind,
        family_id=contact.family_id,
        to_name=contact.name,
        to_address=number,
        subject="",
        body=body,
        created_at=envelope.occurred_at,
        expires_at=expires_at,
    )


def _by_family(refs: list[dict]) -> dict[str, list[tuple[str, str]]]:
    """The (student, course) pairs of each family of a lesson: one message names them all."""
    families: dict[str, list[tuple[str, str]]] = {}
    for ref in refs:
        pair = (ref["student_name"], ref["course_name"])
        families.setdefault(ref["family_id"], []).append(pair)
    return families


def subscriptions(
    public_url: str, email_sender: EmailSender, sms_sender: SmsSender
) -> list[Subscription]:
    base = public_url.rstrip("/")

    def family_erased(session: Session, envelope: Envelope) -> None:
        family_id = uuid.UUID(envelope.data["family_id"])
        privacy.erase(session, family_id, email_sender, sms_sender)

    def signin_link_requested(session: Session, envelope: Envelope) -> None:
        # Sign-in links always go (PRD A21): no choice is consulted.
        data = envelope.data
        family_id = data.get("family_id")  # missing in older events
        if family_id and erasure.erased(session, family_id):
            return
        expires_at = datetime.fromisoformat(data["expires_at"])
        subject, body = rules.signin_link_email(
            data["language"], data["name"], data["url"], expires_at
        )
        delivery.queue(
            session,
            source_id=envelope.id,
            channel="email",
            kind=rules.SIGNIN_LINK,
            family_id=uuid.UUID(family_id) if family_id else None,
            to_name=data["name"],
            to_address=data["email"],
            subject=subject,
            body=body,
            created_at=envelope.occurred_at,
            expires_at=expires_at,
        )

    def trial_invited(session: Session, envelope: Envelope) -> None:
        data = envelope.data
        if erasure.erased(session, data["family_id"]):
            return
        contact = _contact(session, data["family_id"])
        text = rules.trial_email(
            contact.language,
            contact.name,
            student_name=data["student_name"],
            course_name=data["course_name"],
            teacher_name=data["teacher_name"],
            starts_at=datetime.fromisoformat(data["starts_at"]),
            minutes=data["minutes"],
            room=data["room"],
            building=data["building"],
            url=f"{base}/family",
        )
        _email(session, envelope, contact, "trial_invitation", text)

    def place_offered(session: Session, envelope: Envelope) -> None:
        data = envelope.data
        if erasure.erased(session, data["family_id"]):
            return
        contact = _contact(session, data["family_id"])
        text = rules.place_offer_email(
            contact.language,
            contact.name,
            student_name=data["student_name"],
            course_name=data["course_name"],
            teacher_name=data["teacher_name"],
            weekday=int(data["weekday"]),
            time=data["time"],
            start_date=date.fromisoformat(data["start_date"]),
            room=data["room"],
            building=data["building"],
            url=f"{base}/family",
        )
        _email(session, envelope, contact, "place_offer", text)

    def lesson_cancelled(session: Session, envelope: Envelope) -> None:
        data = envelope.data
        starts_at = datetime.fromisoformat(data["starts_at"])
        for family_id, pupils in sorted(_by_family(data["families"]).items()):
            if erasure.erased(session, family_id):
                continue
            contact = _contact(session, family_id)
            text = rules.cancellation_email(
                contact.language,
                contact.name,
                pupils=pupils,
                teacher_name=data["teacher_name"],
                starts_at=starts_at,
                url=f"{base}/family/lessons",
            )
            _email(session, envelope, contact, "lesson_cancellation", text)
            # A text about a lesson that has started tells nobody anything.
            if data["same_day"] and clock.now() < starts_at:
                body = rules.cancellation_sms(
                    contact.language,
                    pupils=pupils,
                    teacher_name=data["teacher_name"],
                    starts_at=starts_at,
                )
                _sms(session, envelope, contact, "lesson_cancellation", body, starts_at)

    def lesson_moved(session: Session, envelope: Envelope) -> None:
        data = envelope.data
        for family_id, pupils in sorted(_by_family(data["families"]).items()):
            if erasure.erased(session, family_id):
                continue
            contact = _contact(session, family_id)
            text = rules.moved_email(
                contact.language,
                contact.name,
                pupils=pupils,
                old_starts_at=datetime.fromisoformat(data["old_starts_at"]),
                new_starts_at=datetime.fromisoformat(data["new_starts_at"]),
                room=data["room"],
                building=data["building"],
                url=f"{base}/family/lessons",
            )
            _email(session, envelope, contact, "lesson_moved", text)

    def families_of(session: Session, refs: list[dict]):
        """(contact, (student, course) pairs) of each family named, erased ones left out."""
        for family_id, pupils in sorted(_by_family(refs).items()):
            if not erasure.erased(session, family_id):
                yield _contact(session, family_id), pupils

    def placement_changed(session: Session, envelope: Envelope) -> None:
        data = envelope.data
        for contact, pupils in families_of(session, data["families"]):
            text = rules.placement_email(
                contact.language,
                contact.name,
                change=data["change"],
                pupils=pupils,
                since=date.fromisoformat(data["from"]),
                teacher_name=data["teacher_name"],
                weekday=int(data["weekday"]),
                time=data["time"],
                room=data["room"],
                building=data["building"],
                url=f"{base}/family",
                ends=[
                    (ref["student_name"], ref["course_name"], date.fromisoformat(ref["end_date"]))
                    for ref in data["families"]
                    if "end_date" in ref and uuid.UUID(ref["family_id"]) == contact.family_id
                ],
            )
            _email(session, envelope, contact, "placement_change", text)

    def lesson_restored(session: Session, envelope: Envelope) -> None:
        data = envelope.data
        for contact, pupils in families_of(session, data["families"]):
            text = rules.restored_email(
                contact.language,
                contact.name,
                pupils=pupils,
                teacher_name=data["teacher_name"],
                starts_at=datetime.fromisoformat(data["starts_at"]),
                url=f"{base}/family/lessons",
            )
            _email(session, envelope, contact, "lesson_restored", text)

    def reenrolment_opened(session: Session, envelope: Envelope) -> None:
        data = envelope.data
        for contact, pupils in families_of(session, data["families"]):
            text = rules.reenrolment_email(
                contact.language,
                contact.name,
                pupils=pupils,
                deadline=date.fromisoformat(data["deadline"]),
                url=f"{base}/family",
            )
            _email(session, envelope, contact, "reenrolment_opened", text)

    def makeup_booked(session: Session, envelope: Envelope) -> None:
        data = envelope.data
        if erasure.erased(session, data["family_id"]):
            return
        contact = _contact(session, data["family_id"])
        text = rules.makeup_email(
            contact.language,
            contact.name,
            student_name=data["student_name"],
            teacher_name=data["teacher_name"],
            starts_at=datetime.fromisoformat(data["starts_at"]),
            room=data["room"],
            building=data["building"],
            url=f"{base}/family/lessons",
        )
        _email(session, envelope, contact, "makeup_booking", text)

    def invoice_issued(session: Session, envelope: Envelope) -> None:
        data = envelope.data
        if erasure.erased(session, data["family_id"]):
            return
        contact = _contact(session, data["family_id"])
        text = rules.invoice_email(
            contact.language,
            contact.name,
            number=data["number"],
            term_name=data["term_name"],
            lines=data["lines"],
            total=data["total"],
            due_date=date.fromisoformat(data["due_date"]),
            variable_symbol=data["variable_symbol"],
            # Missing in events sent before these fields existed.
            account_name=data.get("account_name"),
            account_number=data.get("account_number"),
            url=f"{base}/family/invoices/{data['invoice_id']}",
            cards=data.get("card", True),
            school_address=data.get("school_address") or "",
            school_company_id=data.get("school_company_id") or "",
        )
        _email(session, envelope, contact, "invoice", text)

    def reminder_due(session: Session, envelope: Envelope) -> None:
        data = envelope.data
        if erasure.erased(session, data["family_id"]):
            return
        contact = _contact(session, data["family_id"])
        text = rules.reminder_email(
            contact.language,
            contact.name,
            number=data["number"],
            total=data["total"],
            outstanding=data["outstanding"],
            due_date=date.fromisoformat(data["due_date"]),
            variable_symbol=data["variable_symbol"],
            account_name=data.get("account_name"),
            account_number=data.get("account_number"),
            url=f"{base}/family/invoices/{data['invoice_id']}",
            cards=data.get("card", True),
        )
        _email(session, envelope, contact, "reminder", text)

    return [
        Subscription("identity.account_changed", account_changed),
        Subscription("identity.signin_link_requested", signin_link_requested),
        Subscription("school.family_changed", family_changed),
        Subscription("school.family_erased", family_erased),
        Subscription("school.enrolment_changed", enrolment_changed),
        Subscription("school.place_offered", place_offered),
        Subscription("school.trial_invited", trial_invited),
        Subscription("school.lesson_cancelled", lesson_cancelled),
        Subscription("school.lesson_moved", lesson_moved),
        Subscription("school.makeup_booked", makeup_booked),
        Subscription("school.placement_changed", placement_changed),
        Subscription("school.lesson_restored", lesson_restored),
        Subscription("school.reenrolment_opened", reenrolment_opened),
        Subscription("billing.invoice_issued", invoice_issued),
        Subscription("billing.reminder_due", reminder_due),
    ]
