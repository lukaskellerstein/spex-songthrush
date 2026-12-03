"""The instrument stock, rentals, returns and deposits (A9).

Everything here that writes runs under `payments.lock`, taken before anything is read.
Rent and deposit reach invoices through `invoicing`.
"""

import uuid
from collections.abc import Sequence
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from songthrush_common import clock, erasure
from songthrush_common.errors import ApiError

from . import invoicing, payments, rules
from .models import Enrolment, Family, Instrument, Invoice, InvoiceLine, Rental, RentalPrices


def _instrument(session: Session, instrument_id: uuid.UUID) -> Instrument:
    instrument = session.get(Instrument, instrument_id)
    if instrument is None:
        raise ApiError(404, "instrument_not_found", "No such instrument")
    return instrument


def _rental(session: Session, rental_id: uuid.UUID) -> Rental:
    rental = session.get(Rental, rental_id)
    if rental is None:
        raise ApiError(404, "rental_not_found", "No such rental")
    return rental


def _rented() -> ApiError:
    return ApiError(409, "instrument_rented", "The instrument is rented")


# --- the stock ---------------------------------------------------------------------------


def instrument_row(instrument: Instrument) -> dict:
    return {
        name: getattr(instrument, name)
        for name in ("id", "number", "kind", "size", "condition", "state")
    }


def stock(session: Session) -> list[dict]:
    query = select(Instrument).order_by(Instrument.kind, Instrument.size, Instrument.number)
    return [instrument_row(i) for i in session.scalars(query)]


def _number_free(session: Session, number: str, own: uuid.UUID | None = None) -> None:
    taken = session.scalar(select(Instrument.id).where(Instrument.number == number))
    if taken is not None and taken != own:
        raise ApiError(409, "instrument_number_taken", "The number is in use")


def record(session: Session, **columns) -> dict:
    payments.lock(session)
    _number_free(session, columns["number"])
    instrument = Instrument(state="available", **columns)
    session.add(instrument)
    session.flush()
    return instrument_row(instrument)


def edit(session: Session, instrument_id: uuid.UUID, state: str | None, **columns) -> dict:
    """`state` (available or repair) is left as it is when not given."""
    payments.lock(session)
    instrument = _instrument(session, instrument_id)
    if state is not None and instrument.state == "rented":
        raise _rented()
    _number_free(session, columns["number"], instrument.id)
    for name, value in columns.items():
        setattr(instrument, name, value)
    if state is not None:
        instrument.state = state
    session.flush()
    return instrument_row(instrument)


# --- renting -----------------------------------------------------------------------------


def rentable(session: Session) -> list[dict]:
    """The terms not ended, each with the students who may rent for it."""
    today = clock.today()
    families = {f.family_id: f for f in session.scalars(select(Family))}
    result = []
    for term in invoicing.terms(session):
        if term["end"] < today:
            continue
        students: dict[uuid.UUID, dict] = {}
        for enrolment in session.scalars(
            select(Enrolment)
            .where(Enrolment.term_id == term["term_id"], Enrolment.status == "active")
            .order_by(Enrolment.version)
        ):
            family = families.get(enrolment.family_id)
            if family is not None and family.status == "left":
                continue
            students[enrolment.student_id] = {
                "student_id": enrolment.student_id,
                "student_name": enrolment.student_name,
                "family_name": family.name if family else None,
            }
        if students:
            result.append(
                {
                    "term_id": term["term_id"],
                    "name_cs": term["name_cs"],
                    "students": sorted(
                        students.values(),
                        key=lambda s: (s["student_name"], str(s["student_id"])),
                    ),
                }
            )
    return result


def rent(
    session: Session, instrument_id: uuid.UUID, student_id: uuid.UUID, term_id: uuid.UUID
) -> dict:
    payments.lock(session)
    instrument = _instrument(session, instrument_id)
    if instrument.state == "rented":
        raise _rented()
    if instrument.state == "repair":
        raise ApiError(409, "instrument_in_repair", "The instrument is in repair")
    in_term = session.scalars(
        select(Enrolment).where(Enrolment.term_id == term_id).order_by(Enrolment.version)
    ).all()
    if in_term and in_term[-1].term_end < clock.today():
        raise ApiError(409, "term_ended", "The term has ended")
    # Before the enrolment: leaving ends the enrolments, and this says why.
    family_ids = select(Enrolment.family_id).where(Enrolment.student_id == student_id)
    if session.scalar(
        select(Family.family_id).where(Family.family_id.in_(family_ids), Family.status == "left")
    ):
        raise ApiError(409, "family_left", "The family has left")
    own = [e for e in in_term if e.student_id == student_id and e.status == "active"]
    if not own:
        raise ApiError(409, "student_not_enrolled", "The student is not enrolled in the term")
    name_cs, name_en = invoicing.term_names(own)
    rental = Rental(
        instrument_id=instrument.id,
        family_id=own[-1].family_id,
        student_id=student_id,
        student_name=own[-1].student_name,
        term_id=term_id,
        term_start=in_term[-1].term_start,
        term_name_cs=name_cs,
        term_name_en=name_en,
        rented_on=clock.today(),
    )
    instrument.state = "rented"
    session.add(rental)
    session.flush()
    return rental_rows(session, [rental])[0]


def take_back(
    session: Session,
    rental_id: uuid.UUID,
    *,
    good: bool,
    condition: str,
    repair: bool,
    returned_on: date | None,
) -> dict:
    payments.lock(session)
    rental = _rental(session, rental_id)
    if rental.returned_on is not None:
        raise ApiError(409, "rental_returned", "The instrument is back already")
    day = returned_on or clock.today()
    if not rental.rented_on <= day <= clock.today():
        raise ApiError(422, "return_date_invalid", "Not before the rental, not in the future")
    rental.returned_on = day
    rental.returned_good = good
    # Of an erased family only the instrument's condition is kept.
    rental.return_note = None if erasure.erased(session, rental.family_id) else condition
    instrument = _instrument(session, rental.instrument_id)
    instrument.condition = condition
    instrument.state = "repair" if repair else "available"
    session.flush()
    return rental_rows(session, [rental])[0]


def _billed(session: Session, rentals: Sequence[Rental]) -> set[uuid.UUID]:
    """Those any invoice line names."""
    return set(
        session.scalars(
            select(InvoiceLine.rental_id).where(
                InvoiceLine.rental_id.in_([r.id for r in rentals])
            )
        )
    )


def delete(session: Session, rental_id: uuid.UUID) -> None:
    """A rental recorded by mistake, on no invoice yet. An open one frees the
    instrument."""
    payments.lock(session)
    rental = _rental(session, rental_id)
    if _billed(session, [rental]):
        raise ApiError(409, "rental_billed", "The rental is on an invoice")
    if rental.returned_on is None:
        _instrument(session, rental.instrument_id).state = "available"
    session.delete(rental)
    session.flush()


# --- deposits ----------------------------------------------------------------------------


def _deposit_invoices(session: Session, rentals: Sequence[Rental]) -> dict:
    """The invoice that holds each rental's deposit, for those billed."""
    return dict(
        session.execute(
            select(InvoiceLine.rental_id, Invoice)
            .join(Invoice, Invoice.id == InvoiceLine.invoice_id)
            .where(
                InvoiceLine.kind == "deposit",
                InvoiceLine.rental_id.in_([r.id for r in rentals]),
            )
        ).all()
    )


def repay_deposit(session: Session, rental_id: uuid.UUID, note: str | None) -> dict:
    """The office has sent the deposit back."""
    payments.lock(session)
    rental = _rental(session, rental_id)
    if rental.returned_on is None:
        raise ApiError(409, "rental_not_returned", "The instrument is not back")
    if not rental.returned_good:
        raise ApiError(409, "deposit_not_returnable", "It did not come back in good condition")
    if rental.deposit_repaid_on is not None:
        raise ApiError(409, "deposit_repaid", "The deposit is repaid already")
    invoice = _deposit_invoices(session, [rental]).get(rental.id)
    if invoice is None or not payments.is_paid(session, invoice):
        raise ApiError(409, "deposit_not_paid", "The deposit has not been paid")
    rental.deposit_repaid_on = clock.today()
    rental.deposit_repaid_note = None if erasure.erased(session, rental.family_id) else note
    session.flush()
    return rental_rows(session, [rental])[0]


# --- reading -----------------------------------------------------------------------------


def rental_rows(session: Session, rentals: Sequence[Rental]) -> list[dict]:
    """Rentals as the office sees them."""
    invoices = _deposit_invoices(session, rentals)
    sums = payments.received(session, [i.id for i in invoices.values()])
    instruments = {
        i.id: i
        for i in session.scalars(
            select(Instrument).where(Instrument.id.in_([r.instrument_id for r in rentals]))
        )
    }
    families = dict(session.execute(select(Family.family_id, Family.name)).all())
    billed = _billed(session, rentals)
    rows = []
    for rental in rentals:
        instrument = instruments[rental.instrument_id]
        invoice = invoices.get(rental.id)
        paid = invoice is not None and rules.is_paid(
            invoice.total, sums.get(invoice.id, payments.ZERO)
        )
        rows.append(
            {
                "id": rental.id,
                "instrument_id": instrument.id,
                **{
                    f"instrument_{language}": rules.instrument_label(
                        instrument.kind, instrument.size, instrument.number, language
                    )
                    for language in ("cs", "en")
                },
                "family_id": rental.family_id,
                "family_name": families.get(rental.family_id),
                "student_name": rental.student_name,
                "term_name_cs": rental.term_name_cs,
                "term_name_en": rental.term_name_en,
                "rented_on": rental.rented_on,
                "returned_on": rental.returned_on,
                "returned_good": rental.returned_good,
                "return_note": rental.return_note,
                "deposit": rules.deposit_state(
                    invoice is not None,
                    paid,
                    rental.returned_good,
                    rental.deposit_repaid_on is not None,
                ),
                "deposit_repaid_on": rental.deposit_repaid_on,
                "deposit_repaid_note": rental.deposit_repaid_note,
                "deletable": rental.id not in billed,
            }
        )
    return rows


def rentals(session: Session) -> list[dict]:
    """Open ones first, then by the day they were rented, newest first."""
    query = select(Rental).order_by(
        Rental.returned_on.is_not(None), Rental.rented_on.desc(), Rental.student_name, Rental.id
    )
    return rental_rows(session, session.scalars(query).all())


# What a family is told: not the office's notes, nor other ids.
_FAMILY_FIELDS = (
    "id",
    "student_name",
    "instrument_cs",
    "instrument_en",
    "term_name_cs",
    "term_name_en",
    "rented_on",
    "returned_on",
    "returned_good",
    "deposit",
    "deposit_repaid_on",
)


def family_rentals(session: Session, family_id: uuid.UUID) -> list[dict]:
    """A parent's own rentals (INV-4)."""
    query = (
        select(Rental)
        .where(Rental.family_id == family_id)
        .order_by(Rental.rented_on.desc(), Rental.id)
    )
    return [
        {name: row[name] for name in _FAMILY_FIELDS}
        for row in rental_rows(session, session.scalars(query).all())
    ]


# --- prices ------------------------------------------------------------------------------


def prices(session: Session) -> dict:
    row = session.get(RentalPrices, 1)
    return {"rent": row.rent, "deposit": row.deposit}


def set_prices(session: Session, rent: int, deposit: int) -> dict:
    """For lines made from now on; issued invoices keep theirs."""
    payments.lock(session)
    row = session.get(RentalPrices, 1)
    row.rent, row.deposit = rent, deposit
    session.flush()
    return prices(session)
