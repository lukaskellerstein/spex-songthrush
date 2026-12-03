"""The bank statement file and how a row is matched (contracts/bank-statement.md)."""

import csv
import hashlib
import io
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

HEADER = ["date", "amount", "currency", "variable_symbol", "account_name", "message"]
_AMOUNT = re.compile(r"-?\d{1,12}(\.\d{1,2})?")


class BadFile(Exception):
    def __init__(self, line: int) -> None:
        super().__init__(f"line {line}")
        self.line = line


@dataclass(frozen=True)
class Row:
    day: date
    amount: Decimal
    currency: str
    symbol: str
    account_name: str
    message: str

    @property
    def hash(self) -> str:
        parts = (
            self.day.isoformat(),
            f"{self.amount:.2f}",
            self.currency,
            self.symbol,
            self.account_name,
            self.message,
        )
        return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()


def _row(fields: list[str]) -> Row:
    day, amount, currency, symbol, account_name, message = fields
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day) or not _AMOUNT.fullmatch(amount):
        raise ValueError
    return Row(date.fromisoformat(day), Decimal(amount), currency, symbol, account_name, message)


def parse(content: bytes) -> tuple[list[Row], int]:
    """Returns the incoming rows and how many outgoing ones were left out."""
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise BadFile(content[: error.start].count(b"\n") + 1) from error
    reader = csv.reader(io.StringIO(text), delimiter=";", strict=True)
    rows: list[Row] = []
    ignored = 0
    try:
        if next(reader, None) != HEADER:
            raise BadFile(1)
        for fields in reader:
            if not fields:
                continue
            if len(fields) != len(HEADER):
                raise BadFile(reader.line_num)
            row = _row(fields)
            if row.amount > 0:
                rows.append(row)
            else:
                ignored += 1
    except (ValueError, csv.Error) as error:
        raise BadFile(reader.line_num) from error
    return rows, ignored


def numbered(rows: list[Row]) -> list[tuple[Row, int]]:
    """Each row with how many identical ones the file holds up to it."""
    seen: dict[str, int] = {}
    found = []
    for row in rows:
        seen[row.hash] = seen.get(row.hash, 0) + 1
        found.append((row, seen[row.hash]))
    return found


def key(symbol: str) -> str:
    return symbol.strip().lstrip("0")


def reason(row: Row, due: Mapping[str, Decimal]) -> str | None:
    """Why the row cannot pay an invoice by itself. `due`: symbol -> amount still owed."""
    if row.currency != "CZK":
        return "wrong_currency"
    symbol = key(row.symbol)
    if not symbol:
        return "no_symbol"
    if symbol not in due:
        return "unknown_symbol"
    if due[symbol] <= 0:
        return "already_paid"
    return None if row.amount == due[symbol] else "wrong_amount"
