"""The invoice as a PDF, in Czech or English. No VAT is charged, so none is shown."""

from pathlib import Path

from fpdf import FPDF
from fpdf.enums import XPos, YPos

from billing.models import Invoice, Line

FONTS = Path(__file__).parent / "fonts"

TEXTS = {
    "cs": {
        "invoice": "Faktura", "correction": "Opravný doklad (storno faktury)",
        "supplier": "Dodavatel", "id": "IČO", "customer": "Odběratel",
        "issued": "Datum vystavení", "due": "Datum splatnosti", "item": "Položka",
        "amount": "Částka", "total": "Celkem k úhradě", "reversed": "Celkem stornováno",
        "account": "Číslo účtu", "vs": "Variabilní symbol", "of": "K faktuře",
        "nothing": "Nic neplaťte.",
    },
    "en": {
        "invoice": "Invoice", "correction": "Correction document (invoice cancelled)",
        "supplier": "Supplier", "id": "Company ID", "customer": "Customer",
        "issued": "Date of issue", "due": "Due date", "item": "Item", "amount": "Amount",
        "total": "Total to pay", "reversed": "Total cancelled", "account": "Bank account",
        "vs": "Variable symbol", "of": "For invoice", "nothing": "Nothing to pay.",
    },
}


def money(amount: int) -> str:
    return f"{amount:,}".replace(",", " ") + " CZK"


def day(value) -> str:
    return f"{value.day}. {value.month}. {value.year}" if value else "—"


def render(invoice: Invoice, lines: list[Line], language: str, correction: bool = False) -> bytes:
    language = "en" if language == "en" else "cs"
    t = TEXTS[language]
    page = FPDF(format="A4")
    page.add_font("dejavu", "", str(FONTS / "DejaVuSans.ttf"))
    page.add_font("dejavu", "B", str(FONTS / "DejaVuSans-Bold.ttf"))
    page.add_page()

    def text(value: str, bold: bool = False, size: int = 10) -> None:
        page.set_font("dejavu", "B" if bold else "", size)
        page.multi_cell(0, size * 0.55, value, new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    sign = -1 if correction else 1
    number = invoice.correction_number if correction else (invoice.number or "—")
    text(f"{t['correction' if correction else 'invoice']} {number}", True, 16)
    if correction:
        text(f"{t['of']} {invoice.number}")
    page.ln(4)
    issuer = invoice.issuer or {}
    text(t["supplier"], True)
    for value in (issuer.get("name"), issuer.get("address"),
                  f"{t['id']}: {issuer.get('id_number', '')}"):
        text(value or "")
    page.ln(3)
    text(t["customer"], True)
    text(", ".join(p["name"] for p in invoice.customer["parents"]) or invoice.customer["name"])
    page.ln(3)
    text(f"{t['issued']}: {day(invoice.cancelled_on if correction else invoice.issued_on)}")
    if not correction:
        text(f"{t['due']}: {day(invoice.due_on)}")
    page.ln(5)

    def row(left: str, right: str, bold: bool = False) -> None:
        page.set_font("dejavu", "B" if bold else "", 9)
        top = page.get_y()
        page.multi_cell(140, 5.5, left, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        bottom = page.get_y()
        page.set_xy(150, top)
        page.cell(50, 5.5, right, align="R")
        page.set_xy(page.l_margin, bottom + 1)

    row(t["item"], t["amount"], True)
    for line in lines:
        row(line.text_en if language == "en" else line.text_cs, money(sign * line.amount))
    page.ln(2)
    row(t["reversed" if correction else "total"], money(sign * invoice.total), True)
    page.ln(6)
    if not correction and invoice.number:
        if invoice.total > 0:
            text(f"{t['account']}: {issuer.get('bank_account', '')}")
            text(f"{t['vs']}: {invoice.number.replace('-', '')}")
        else:
            text(t["nothing"])
    return bytes(page.output())
