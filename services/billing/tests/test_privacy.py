"""A family's data: the export, erasure, the ten years of invoices, and what is owed."""

import uuid

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app import privacy, rules
from app.jobs import jobs
from app.models import (
    BankRow,
    Credit,
    Enrolment,
    Family,
    FamilyBlock,
    Invoice,
    InvoiceLine,
    Payment,
    Rental,
)
from songthrush_common.scheduler import run_job

from .conftest import at, bank, ok, refused, uid


def export(office, family: str) -> dict:
    return ok(office.get(f"/internal/families/{family}/export", role="service"))


def erase(office, family: str, event_id=None) -> bool:
    return office.event("school.family_erased", {"family_id": family}, event_id)


def purge(office) -> None:
    all_jobs = jobs(office.app.state.settings)
    assert run_job(office.db, next(job for job in all_jobs if job.name == "purge-invoices"))


def count(office, model, *where) -> int:
    with office.db.session() as session:
        return len(session.scalars(select(model).where(*where)).all())


def two_families(office) -> tuple[str, str]:
    """Each with a child, a rental (one returned, one open), an invoice and money."""
    one = office.family(1, name="Nováková", parent_name="Jana Nováková")
    two = office.family(2, name="Dvořák", parent_name="Petr Dvořák")
    office.enrol(one, 1, student_name="Eliška Nováková")
    office.enrol(two, 2, student_name="Adam Dvořák")
    office.take_back(office.rent(office.instrument("V-01"), 1), condition="Eliška OK")
    office.rent(office.instrument("V-02"), 1)
    office.rent(office.instrument("V-03"), 2)
    office.refund(one, 1, 100, "2026-09-07", student_name="Eliška Nováková")
    office.issue()
    return one, two


def invoice_of(office, family: str) -> dict:
    return next(i for i in ok(office.get("/invoices")) if i["family_id"] == family)


def money(office, one: str, two: str) -> None:
    mine, theirs = invoice_of(office, one), invoice_of(office, two)
    ok(
        office.upload(
            # Pays mine.
            bank(f"{mine['total']}.00", mine["variable_symbol"], name="Babicka", note="za Elišku"),
            # Pays nothing, names mine: by the family's name, and by somebody else's.
            bank("10.00", mine["variable_symbol"], name="NOVAKOVA Jana", note="cast"),
            bank("11.00", mine["variable_symbol"], name="Cizi Clovek", note="omyl"),
            # The other family's.
            bank(f"{theirs['total']}.00", theirs["variable_symbol"], name="Dvorak Petr"),
        )
    )


def test_every_table_is_covered_or_holds_nothing_of_a_family(db):
    with db.engine.connect() as connection:
        tables = set(
            connection.scalars(
                text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
            )
        )
    assert tables == privacy.FAMILY_TABLES | privacy.OTHER_TABLES
    assert not privacy.FAMILY_TABLES & privacy.OTHER_TABLES


def test_names_are_compared_without_case_accents_and_order():
    assert rules.name_words("NOVAKOVA  Jana") == rules.name_words("Jana Nováková")
    assert rules.name_words("Jana Nováková") != rules.name_words("Jana Novák")
    assert rules.name_words("  ") == ()


def test_the_export_holds_the_family_alone_and_no_secret(office):
    one, two = two_families(office)
    money(office, one, two)
    response = office.get(f"/internal/families/{one}/export", role="service")
    exported = ok(response)
    assert set(exported) == (privacy.FAMILY_TABLES - {"outbox"}) | {"events"}
    for name in ("families", "enrolments", "invoices", "invoice_lines", "payments",
                 "bank_rows", "credits", "credit_uses", "rentals", "events"):
        assert exported[name], name
    assert sorted(row["amount"] for row in exported["bank_rows"])[0] == "10.00"
    assert len(exported["bank_rows"]) == 2
    for foreign in ("Dvořák", "Dvorak", "Cizi", "Adam", two, '"identity"'):
        assert foreign not in response.text, foreign


def test_the_export_of_a_card_payment_has_no_page_to_open(office):
    one, _ = two_families(office)
    invoice = invoice_of(office, one)
    url = ok(office.parent(one, "POST", f"/family/invoices/{invoice['id']}/pay"))["url"]
    response = office.get(f"/internal/families/{one}/export", role="service")
    assert ok(response)["card_payments"]
    assert url.rsplit("/", 1)[1] not in response.text


def test_erasure_keeps_invoices_and_blanks_the_rest(office):
    one, two = two_families(office)
    money(office, one, two)
    theirs = export(office, two)
    mine = invoice_of(office, one)
    document = office.invoice(mine["id"])

    assert erase(office, one)
    assert office.invoice(mine["id"]) == {**document, "language": "cs"}
    assert export(office, two) == theirs
    for model in (Family, Enrolment, FamilyBlock):
        assert count(office, model, model.family_id == uuid.UUID(one)) == 0
    with office.db.session() as session:
        rows = {str(r.amount): r for r in session.scalars(select(BankRow))}
        assert (rows[f"{mine['total']}.00"].account_name, rows["10.00"].account_name) == ("", "")
        assert rows["10.00"].message == "" and rows["11.00"].account_name == "Cizi Clovek"
        rentals = session.scalars(select(Rental).where(Rental.family_id == uuid.UUID(one))).all()
        assert [(r.student_name, r.return_note) for r in rentals] == [("", None), ("", None)]
        assert session.scalars(select(Credit)).one().student_name == ""
    events = export(office, one)["events"]
    assert events == [] and "Eliška" not in str([e for e in office.events("billing.invoice_issued")])
    assert ok(office.get("/credits")) == []
    # The same file again: nothing is new, nothing comes back.
    money_again = office.upload(
        bank("10.00", mine["variable_symbol"], name="NOVAKOVA Jana", note="cast")
    )
    assert ok(money_again)["known"] == 1


def test_an_unbilled_returned_rental_goes_and_an_open_one_stays(office):
    one = office.family(1)
    office.enrol(one, 1)
    office.take_back(office.rent(office.instrument("V-01"), 1))
    open_one = office.rent(office.instrument("V-02"), 1)
    erase(office, one)
    assert [r["id"] for r in office.rentals()] == [open_one["id"]]
    assert ok(office.take_back(open_one, condition="poznámka o rodině"))["return_note"] is None
    assert office.stock()["V-02"]["condition"] == "poznámka o rodině"


def test_after_erasure_late_events_and_jobs_bring_nothing_back(office):
    one, two = two_families(office)
    sent = dict(next(iter(office.enrolments.values())))
    first = uuid.uuid4()
    assert erase(office, one, first)
    assert erase(office, one, first) is False
    assert erase(office, one)
    office.family(1, parent_name="Vrácená")
    office.event("school.enrolment_changed", {**sent, "version": 99})
    office.enrol(one, 3)
    office.refund(one, 5, 300, "2026-09-14")
    assert count(office, Family) == 1 and count(office, Credit) == 1
    assert count(office, Enrolment, Enrolment.family_id == uuid.UUID(one)) == 0

    # Issuing, reminding and blocking pass it by; the other family still gets both.
    assert office.preview()["families"] == [] and office.preview()["skipped"] == []
    before = len(office.events("billing.reminder_due"))
    at("2026-12-01")
    office.job()
    assert [e["family_id"] for e in office.events("billing.reminder_due")][before:] == [two]
    assert [e["family_id"] for e in office.events("billing.family_block_changed")] == [two]
    # Money may still come for its invoice: no names with it, and still no block event.
    mine = invoice_of(office, one)
    ok(office.upload(bank(f"{mine['total']}.00", mine["variable_symbol"], name="Jana", note="x")))
    assert (office.row(state="matched")["account_name"]) == ""
    assert [e["family_id"] for e in office.events("billing.family_block_changed")] == [two]
    credit = uid(200_001)
    refused(office.post(f"/credits/{credit}/repaid"), 404, "credit_not_found")


def test_a_row_that_does_not_pay_an_erased_invoice_by_itself_keeps_its_words(office):
    one, _ = two_families(office)
    mine = invoice_of(office, one)
    erase(office, one)
    ok(office.upload(bank("10.00", mine["variable_symbol"], name="Cizi Clovek", note="omyl")))
    row = office.row(state="unmatched")
    assert (row["account_name"], row["message"]) == ("Cizi Clovek", "omyl")
    # Assigning it to the erased family's invoice takes the words at once, and they
    # do not come back (audit finding 14).
    ok(office.post(f"/bank/rows/{row['id']}/assign", {"invoice_id": mine["id"]}))
    ok(office.post(f"/bank/rows/{row['id']}/undo"))
    row = office.row(state="unmatched")
    assert (row["account_name"], row["message"]) == ("", "")


def test_invoices_go_ten_years_after_issue_and_only_then(office):
    one, two = two_families(office)
    money(office, one, two)
    at("2036-08-18")
    erase(office, one)
    purge(office)  # issued ten years ago today: not yet
    assert count(office, Invoice) == 2
    at("2036-08-19")
    lines = count(office, InvoiceLine)
    purge(office)
    purge(office)
    assert [i["family_id"] for i in ok(office.get("/invoices"))] == [two]
    assert count(office, InvoiceLine) < lines
    with office.db.session() as session:
        kept = session.scalar(select(Invoice))
        assert session.scalars(
            select(Payment).where(Payment.invoice_id != kept.id)
        ).all() == []
    assert ok(office.get("/rentals")) is not None


def test_the_trigger_refuses_a_young_invoice_and_any_update(office):
    one, _ = two_families(office)

    def attempt(statement: str, before: str | None):
        with pytest.raises(DBAPIError, match="never updated or deleted"):
            with office.db.session() as session:
                if before:
                    session.execute(
                        text("SELECT set_config('songthrush.purge_before', :d, true)"),
                        {"d": before},
                    )
                session.execute(text(statement))

    attempt("DELETE FROM invoice_lines", None)
    attempt("DELETE FROM invoice_lines", "2026-08-18")  # issued that very day
    attempt("DELETE FROM invoices WHERE total = 0 OR total > 0", "2026-08-18")
    attempt("UPDATE invoices SET family_name = ''", "2099-01-01")
    attempt("UPDATE invoice_lines SET student_name = ''", "2099-01-01")


def test_a_family_not_erased_keeps_its_old_invoices(office):
    two_families(office)
    at("2040-01-01")
    purge(office)
    assert count(office, Invoice) == 2


def test_ten_years_back():
    from datetime import date

    assert rules.years_before(date(2036, 8, 18), 10) == date(2026, 8, 18)
    assert rules.years_before(date(2036, 2, 29), 10) == date(2026, 2, 28)


def test_the_numbers_hold_every_unpaid_invoice(office):
    assert ok(office.get("/numbers/unpaid")) == {"owed": "0.00", "invoices": []}
    one, two = two_families(office)
    mine, theirs = invoice_of(office, one), invoice_of(office, two)
    ok(office.upload(bank("100.00", mine["variable_symbol"])))
    row = office.row(state="unmatched")
    ok(office.assign(row, mine))
    owed = ok(office.get("/numbers/unpaid", role="director"))
    assert [(i["number"], i["outstanding"]) for i in owed["invoices"]] == [
        (mine["number"], f"{mine['total'] - 100}.00"),
        (theirs["number"], f"{theirs['total']}.00"),
    ]
    assert owed["owed"] == f"{mine['total'] + theirs['total'] - 100}.00"
    for role in ("teacher", "parent"):
        refused(office.get("/numbers/unpaid", role=role), 403, "forbidden")
