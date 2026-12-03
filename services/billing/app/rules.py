"""Money, rental and pay rules as pure functions (AD-13).

Money is whole CZK rounded down. Bank amounts and their sums are `Decimal`.
"""

import codecs
import csv
import hashlib
import hmac
import io
import json
import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

CURRENCY = "CZK"
DUE_AFTER = timedelta(days=14)
ISSUE_BEFORE_TERM = timedelta(days=14)
REMIND_AFTER = timedelta(days=7)
BLOCK_AFTER = timedelta(days=30)
BANK_HEADER = "date;amount;currency;variable_symbol;account_name;message"


# --- amounts of courses ------------------------------------------------------------------


def course_amount(term_price: int, lessons_billable: int, lessons_total: int) -> int:
    """D8, A3: the term price for the lessons that are left, rounded down."""
    if lessons_total <= 0:
        return 0
    return term_price * lessons_billable // lessons_total


def line_discount(amount: int) -> int:
    """D7: 10 % off, the discounted amount rounded down."""
    return amount - amount * 9 // 10


def full_payer(totals: Mapping[UUID, int]) -> UUID:
    """The child with the highest pre-discount course total; a tie: the lowest id."""
    return min(totals, key=lambda student: (-totals[student], str(student)))


@dataclass(frozen=True)
class Charge:
    """One course of one child in a term: what it costs, charged already or not."""

    student_id: UUID
    enrolment_id: UUID
    amount: int
    invoiced: bool


@dataclass(frozen=True)
class CoursePart:
    """What a new invoice holds for courses.

    `new` are the charges not invoiced yet; `discounts` is the change of each child's
    discount (positive: more discount now, negative: some is taken back).
    """

    new: tuple[Charge, ...]
    discounts: Mapping[UUID, int]

    @property
    def amount(self) -> int:
        return sum(c.amount for c in self.new) - sum(self.discounts.values())

    @property
    def issue(self) -> bool:
        return bool(self.new) and self.amount > 0


def course_part(charges: Sequence[Charge], given: Mapping[UUID, int]) -> CoursePart:
    """A4: what the family should owe for the term, less what is invoiced already.

    `charges` holds every course of the family in the term, `given` the discount each
    child has had on earlier invoices.
    """
    totals: dict[UUID, int] = {}
    for charge in charges:
        totals[charge.student_id] = totals.get(charge.student_id, 0) + charge.amount
    changes: dict[UUID, int] = {}
    if totals:
        full = full_payer(totals)
        for student in totals:
            now = 0
            if student != full:
                now = sum(line_discount(c.amount) for c in charges if c.student_id == student)
            change = now - given.get(student, 0)
            if change:
                changes[student] = change
    return CoursePart(tuple(c for c in charges if not c.invoiced), changes)


# --- money back --------------------------------------------------------------------------


@dataclass(frozen=True)
class Waiting:
    credit_id: UUID
    lesson_date: date
    remaining: int


def allocate_credits(credits: Iterable[Waiting], amount: int) -> list[tuple[UUID, int]]:
    """A1: oldest lesson first, never below 0; what is left over stays for later."""
    used = []
    for credit in sorted(credits, key=lambda c: (c.lesson_date, str(c.credit_id))):
        part = min(credit.remaining, amount)
        if part > 0:
            used.append((credit.credit_id, part))
            amount -= part
    return used


# --- rentals -----------------------------------------------------------------------------

_INSTRUMENT_NAMES = {
    "violin": ("Housle", "Violin"),
    "cello": ("Violoncello", "Cello"),
    "flute": ("Flétna", "Flute"),
    "guitar": ("Kytara", "Guitar"),
}


def instrument_label(kind: str, size: str | None, number: str, language: str) -> str:
    """How an instrument is named on an invoice and to its family."""
    name = _INSTRUMENT_NAMES[kind][1 if language == "en" else 0]
    sized = f"{name} {size}" if size else name
    return f"{sized}, {'no.' if language == 'en' else 'č.'} {number}"


def rental_covers(
    term_id: UUID,
    term_start: date,
    rented_term_id: UUID,
    rented_term_start: date,
    returned_on: date | None,
) -> bool:
    """A9: whether a rental owes rent for a term. The term it was rented for always; a
    later one while the instrument had not come back before it began."""
    if term_id == rented_term_id:
        return True
    return term_start >= rented_term_start and (returned_on is None or returned_on >= term_start)


def deposit_due(billed: bool, returned_good: bool | None) -> bool:
    """Once; no longer if the instrument is already back in good condition."""
    return not billed and returned_good is not True


def deposit_state(billed: bool, paid: bool, returned_good: bool | None, repaid: bool) -> str:
    """Where a rental's deposit is; `returned_good` is None while the rental is open."""
    if repaid:
        return "repaid"
    if not billed:
        return "not_charged" if returned_good else "not_billed"
    if not paid:
        return "unpaid"
    if returned_good is None:
        return "paid"
    return "to_repay" if returned_good else "kept"


# --- teachers' pay -----------------------------------------------------------------------


@dataclass(frozen=True)
class Rate:
    valid_from: date
    individual: int  # CZK per hour
    group: int


def rate_on(rates: Iterable[Rate], day: date) -> Rate | None:
    """The newest rate that applies on the day."""
    return max((r for r in rates if r.valid_from <= day), key=lambda r: r.valid_from, default=None)


@dataclass(frozen=True)
class Taught:
    """A lesson that was held."""

    teacher_id: UUID
    teacher_name: str
    date: date
    kind: str  # individual | group
    minutes: int


@dataclass(frozen=True)
class Pay:
    teacher_id: UUID
    teacher_name: str
    individual_minutes: int
    group_minutes: int
    pay: int


def month_pay(
    lessons: Iterable[Taught], rates: Mapping[UUID, Sequence[Rate]]
) -> tuple[list[Pay], list[tuple[UUID, str]]]:
    """A10: each teacher's minutes and pay, at the rate of each lesson's date, rounded down
    once for the month; and the teachers with a lesson for which no rate applies."""
    names: dict[UUID, str] = {}
    minutes: dict[tuple[UUID, str], int] = {}
    sixtieths: dict[UUID, int] = {}
    missing: set[UUID] = set()
    for lesson in lessons:
        teacher = lesson.teacher_id
        names[teacher] = lesson.teacher_name
        key = (teacher, lesson.kind)
        minutes[key] = minutes.get(key, 0) + lesson.minutes
        rate = rate_on(rates.get(teacher, ()), lesson.date)
        if rate is None:
            missing.add(teacher)
            continue
        hourly = rate.group if lesson.kind == "group" else rate.individual
        sixtieths[teacher] = sixtieths.get(teacher, 0) + lesson.minutes * hourly
    order = sorted(names, key=lambda t: (names[t], str(t)))
    rows = [
        Pay(
            t,
            names[t],
            minutes.get((t, "individual"), 0),
            minutes.get((t, "group"), 0),
            sixtieths.get(t, 0) // 60,
        )
        for t in order
        if t not in missing
    ]
    return rows, [(t, names[t]) for t in order if t in missing]


def hours_text(minutes: int) -> str:
    """Hours with a decimal comma and two places, rounded down: 105 -> "1,75"."""
    hundredths = minutes * 100 // 60
    return f"{hundredths // 100},{hundredths % 100:02d}"


PAY_HEADER = (
    "měsíc",
    "učitel",
    "individuální hodiny",
    "skupinové hodiny",
    "hodiny celkem",
    "odměna Kč",
)


def _plain_text(value: str) -> str:
    """A spreadsheet must not read a name as a formula."""
    return f"'{value}" if value.startswith(("=", "+", "-", "@")) else value


def pay_csv(month: str, rows: Iterable[Pay]) -> bytes:
    """The accountant's file: `;`, UTF-8 with a byte order mark."""
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";", lineterminator="\r\n")
    writer.writerow(PAY_HEADER)
    for row in rows:
        writer.writerow(
            [
                month,
                _plain_text(row.teacher_name),
                hours_text(row.individual_minutes),
                hours_text(row.group_minutes),
                hours_text(row.individual_minutes + row.group_minutes),
                row.pay,
            ]
        )
    return codecs.BOM_UTF8 + out.getvalue().encode()


# --- numbers and dates -------------------------------------------------------------------


def invoice_number(year: int, seq: int) -> str:
    return f"{year}-{seq:04d}"


def variable_symbol(number: str) -> str:
    return number.replace("-", "")


def due_date(issued_on: date) -> date:
    return issued_on + DUE_AFTER


def issue_from(term_start: date) -> date:
    """Two weeks before the term, as the school means to send its invoices."""
    return term_start - ISSUE_BEFORE_TERM


def reminder_due(due_on: date, today: date) -> bool:
    return today >= due_on + REMIND_AFTER


def late(due_on: date, today: date) -> bool:
    """For the unpaid list and the block (A8)."""
    return today >= due_on + BLOCK_AFTER


def is_paid(total: int, received: Decimal) -> bool:
    return received >= total


def outstanding(total: int, received: Decimal) -> Decimal:
    return max(Decimal(total) - received, Decimal(0)).quantize(Decimal("0.01"))


# --- the bank file -----------------------------------------------------------------------


class BankFileError(Exception):
    def __init__(self, line: int) -> None:
        super().__init__(f"line {line}")
        self.line = line


@dataclass(frozen=True)
class BankLine:
    date: date
    amount: Decimal  # 2 places; negative: money going out
    currency: str
    variable_symbol: str
    account_name: str
    message: str

    def fields(self) -> list[str]:
        return [
            self.date.isoformat(),
            str(self.amount),
            self.currency,
            self.variable_symbol,
            self.account_name,
            self.message,
        ]


_DATE = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)
_AMOUNT = re.compile(r"-?\d{1,10}(\.\d{1,2})?", re.ASCII)
_CURRENCY = re.compile(r"[A-Za-z]{3}", re.ASCII)
_SYMBOL = re.compile(r"\d{0,10}", re.ASCII)


def _decode(raw: bytes) -> str:
    """UTF-8 (with or without a byte order mark), else Windows-1250."""
    raw = raw.removeprefix(codecs.BOM_UTF8)
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        try:
            text = raw.decode("cp1250")
        except UnicodeDecodeError as error:
            raise BankFileError(raw.count(b"\n", 0, error.start) + 1) from None
    if "\0" in text:  # not a text file; the database could not hold it either
        raise BankFileError(text.count("\n", 0, text.index("\0")) + 1)
    return text


def _bank_line(fields: list[str]) -> BankLine:
    """Raises ValueError for anything that is not a row of the statement."""
    if len(fields) != 6:
        raise ValueError("six fields")
    day, amount, currency, symbol, name, message = (field.strip() for field in fields)
    for pattern, value in (
        (_DATE, day),
        (_AMOUNT, amount),
        (_CURRENCY, currency),
        (_SYMBOL, symbol),
    ):
        if not pattern.fullmatch(value):
            raise ValueError("field")
    return BankLine(
        date.fromisoformat(day),
        Decimal(amount).quantize(Decimal("0.01")),
        currency.upper(),
        symbol,
        name,
        message,
    )


def parse_bank_file(raw: bytes) -> list[BankLine]:
    """Every row of the file, or `BankFileError` with the line (the header is line 1)."""
    lines = _decode(raw).replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if lines[0] != BANK_HEADER:
        raise BankFileError(1)
    reader = csv.reader((line + "\n" for line in lines[1:]), delimiter=";", strict=True)
    rows: list[BankLine] = []
    number = 2  # of the line the next record starts on
    try:
        for fields in reader:
            if any(field.strip() for field in fields) or len(fields) > 1:
                rows.append(_bank_line(fields))
            number = reader.line_num + 2
    except (csv.Error, ValueError):
        raise BankFileError(number) from None
    return rows


def row_identities(rows: Sequence[BankLine]) -> list[str]:
    """What makes a row the same row in another file: its fields, and which occurrence
    of them in the file it is (two equal rows of one file are two payments)."""
    seen: dict[tuple[str, ...], int] = {}
    identities = []
    for row in rows:
        key = tuple(row.fields())
        seen[key] = seen.get(key, 0) + 1
        text = json.dumps([*key, seen[key]], ensure_ascii=False)
        identities.append(hashlib.sha256(text.encode()).hexdigest())
    return identities


def pays_alone(row: BankLine, total: int) -> bool:
    """A7: whether this row by itself pays the unpaid invoice that its symbol names."""
    return row.currency == CURRENCY and row.amount > 0 and row.amount == total


def assignable(currency: str, amount: Decimal) -> bool:
    return currency == CURRENCY and amount > 0


# --- personal data -----------------------------------------------------------------------

INVOICE_YEARS = 10  # the law


def years_before(day: date, years: int) -> date:
    """The same day `years` earlier; for a 29 February that is not there, the 28th."""
    try:
        return day.replace(year=day.year - years)
    except ValueError:
        return day.replace(year=day.year - years, day=28)


def name_words(name: str) -> tuple[str, ...]:
    """A name's words without case, accents and order: "NOVAKOVA Jana" = "Jana Nováková"."""
    decomposed = unicodedata.normalize("NFKD", name.casefold())
    plain = "".join(c for c in decomposed if not unicodedata.combining(c))
    return tuple(sorted(re.findall(r"\w+", plain)))


# --- the card provider's callback --------------------------------------------------------


def signature(secret: str, body: bytes) -> str:
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def signature_valid(secret: str, body: bytes, given: str | None) -> bool:
    if not given:
        return False
    return hmac.compare_digest(signature(secret, body).encode(), given.encode())
