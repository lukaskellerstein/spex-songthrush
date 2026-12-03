"""Money rules as pure functions (AD-13).

Money is whole CZK rounded down. Bank amounts and their sums are `Decimal`.
"""

import codecs
import csv
import hashlib
import hmac
import json
import re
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


# --- the card provider's callback --------------------------------------------------------


def signature(secret: str, body: bytes) -> str:
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def signature_valid(secret: str, body: bytes, given: str | None) -> bool:
    if not given:
        return False
    return hmac.compare_digest(signature(secret, body).encode(), given.encode())
