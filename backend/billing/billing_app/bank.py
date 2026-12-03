"""The bank statement file: `date;amount;currency;variable_symbol;account_name;message`."""
import csv
import io
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation

from st_common.errors import AppError

COLUMNS = ["date", "amount", "currency", "variable_symbol", "account_name", "message"]


@dataclass(frozen=True)
class Row:
    date: date
    amount: Decimal
    currency: str
    variable_symbol: str
    account_name: str
    message: str
    key: str  # the same transaction in two files has the same key


def parse(content: bytes) -> list[Row]:
    """Read the whole file, or nothing: one bad line rejects it."""
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("cp1250", errors="replace")
    lines = list(csv.reader(io.StringIO(text), delimiter=";"))
    if not lines or [c.strip().lower() for c in lines[0]] != COLUMNS:
        raise AppError("bank_file_header", 422)
    rows, seen = [], {}
    for number, cells in enumerate(lines[1:], start=2):
        if not any(c.strip() for c in cells):
            continue
        try:
            if len(cells) != len(COLUMNS):
                raise ValueError
            day, amount, currency, symbol, name, message = (c.strip() for c in cells)
            value = Decimal(amount.replace(" ", "").replace(",", ".")).quantize(Decimal("0.01"))
            when = date.fromisoformat(day)
        except (ValueError, InvalidOperation):
            raise AppError("bank_file_line", 422, line=number) from None
        base = "|".join([when.isoformat(), str(value), currency.upper(), symbol, name, message])
        # Two equal payments on one day are both real: number them.
        seen[base] = seen.get(base, 0) + 1
        rows.append(Row(when, value, currency.upper()[:3], symbol[:20], name[:200], message[:300],
                        f"{base}|{seen[base]}"))
    return rows


def refusal(row_currency: str, symbol: str, amount: Decimal, invoice_total: int | None,
            invoice_status: str | None) -> str | None:
    """Why a payment does not pay an invoice by itself, or None if it does."""
    if row_currency != "CZK":
        return "currency"
    if not symbol:
        return "no_symbol"
    if invoice_status is None:
        return "unknown_symbol"
    if invoice_status == "paid":
        return "already_paid"
    if invoice_status == "cancelled":
        return "invoice_cancelled"
    if amount != invoice_total:
        return "wrong_amount"
    return None
