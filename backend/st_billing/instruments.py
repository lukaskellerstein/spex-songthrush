"""Our own instruments: numbers, rentals, returns, repairs and deposits."""
from datetime import timedelta

from sqlalchemy import select

from st_common import clock
from st_common.errors import ApiError, not_found

from . import invoicing
from .models import Enrolment, Instrument, Invoice, Rental


def add(s, number: str, kind: str, size: str = "", condition: str = "") -> Instrument:
    if s.scalar(select(Instrument.id).where(Instrument.number == number)):
        raise ApiError("number_taken", 409)
    item = Instrument(number=number, kind=kind, size=size, condition=condition)
    s.add(item)
    s.flush()
    return item


def open_rental(s, instrument_id: str) -> Rental | None:
    return s.scalar(select(Rental).where(Rental.instrument_id == instrument_id, Rental.returned_on.is_(None)))


def _just_swapped(s, student_id: str, kind: str) -> Rental | None:
    """A rental of the same kind of instrument, returned in good condition in the last two weeks."""
    s.flush()
    taken = select(Rental.replaces_id).where(Rental.replaces_id.is_not(None))
    return s.scalar(select(Rental).join(Instrument).where(
        Rental.student_id == student_id, Instrument.kind == kind, Rental.returned_good.is_(True),
        Rental.returned_on >= clock.today() - timedelta(14), Rental.id.not_in(taken))
        .order_by(Rental.returned_on.desc()).limit(1))


def _get(s, instrument_id: str) -> Instrument:
    item = s.get(Instrument, instrument_id, with_for_update=True)
    if item is None:
        raise not_found()
    return item


def rent(s, instrument_id: str, student_id: str, term_id: str) -> Rental:
    invoicing.lock(s)
    item = _get(s, instrument_id)
    invoicing.get_term(s, term_id)
    if item.in_repair or open_rental(s, item.id):
        raise ApiError("instrument_unavailable", 409)
    student = s.scalar(select(Enrolment).where(Enrolment.student_id == student_id).limit(1))
    if student is None:
        raise ApiError("not_a_student")
    rental = Rental(instrument_id=item.id, family_id=student.family_id, student_id=student_id,
                    student_name=student.student_name, from_term_id=term_id, started=clock.today())
    if swapped := _just_swapped(s, student_id, item.kind):
        rental.replaces_id = swapped.id
        if swapped.deposit_returned_on is None:
            # The deposit stays with us and now belongs to the new instrument.
            rental.deposit_invoice_id, swapped.deposit_invoice_id = swapped.deposit_invoice_id, None
    s.add(rental)
    s.flush()
    return rental


def _rental(s, rental_id: str) -> Rental:
    rental = s.get(Rental, rental_id, with_for_update=True)
    if rental is None:
        raise not_found()
    return rental


def give_back(s, rental_id: str, condition: str, good: bool, repair: bool) -> None:
    rental = _rental(s, rental_id)
    if rental.returned_on:
        raise ApiError("wrong_status")
    rental.returned_on, rental.return_condition, rental.returned_good = clock.today(), condition, good
    item = _get(s, rental.instrument_id)
    item.condition, item.in_repair = condition, repair


def deposit_due(s, rental: Rental) -> bool:
    """Back in good condition, and the family had actually paid the deposit."""
    if not rental.returned_good or rental.deposit_returned_on or not rental.deposit_invoice_id:
        return False
    return s.get(Invoice, rental.deposit_invoice_id).paid_on is not None


def pay_back_deposit(s, rental_id: str) -> None:
    s.flush()
    rental = _rental(s, rental_id)
    if not deposit_due(s, rental):
        raise ApiError("deposit_not_due")
    rental.deposit_returned_on = clock.today()


def set_repair(s, instrument_id: str, in_repair: bool) -> None:
    item = _get(s, instrument_id)
    if in_repair and open_rental(s, item.id):
        raise ApiError("instrument_unavailable", 409)
    item.in_repair = in_repair
