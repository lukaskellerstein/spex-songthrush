"""The invoice as a page that prints well, drawn from the stored snapshot (R14). No VAT."""

from collections.abc import Callable

from app.db.models import Invoice

TEXTS = {
    "cs": {
        "title": "Faktura",
        "issued": "Vystaveno",
        "due": "Splatnost",
        "to": "Odběratel",
        "company": "IČO",
        "account": "Účet",
        "symbol": "Variabilní symbol",
        "what": "Položka",
        "amount": "Částka",
        "total": "Celkem k úhradě",
        "lessons": "lekcí",
        "discount": "sourozenecká sleva {percent} %",
        "course": "Kurzovné",
        "adjustment": "Úprava kurzovného",
        "rent": "Nájem nástroje",
        "rent_adjustment": "Úprava nájmu nástroje",
        "deposit": "Kauce",
        "credit_used": "Přeplatek",
        "term": "Pololetí",
    },
    "en": {
        "title": "Invoice",
        "issued": "Issued",
        "due": "Due",
        "to": "Billed to",
        "company": "Company ID",
        "account": "Bank account",
        "symbol": "Variable symbol",
        "what": "Item",
        "amount": "Amount",
        "total": "Total to pay",
        "lessons": "lessons",
        "discount": "{percent} % sibling discount",
        "course": "Course fee",
        "adjustment": "Course fee adjustment",
        "rent": "Instrument rent",
        "rent_adjustment": "Instrument rent adjustment",
        "deposit": "Deposit",
        "credit_used": "Credit",
        "term": "Term",
    },
}


def render(
    invoice: Invoice, language: str, symbol: Callable[[str], str], escape: Callable[[str], str]
) -> str:
    t = TEXTS[language]
    shot = invoice.snapshot
    school = shot["school"]
    rows = []
    for line in shot["lines"]:
        label = t[line["kind"]]
        if line.get("student"):
            label += f": {line['student']}, {line[f'course_{language}']}"
            label += f" ({line['lessons']}/{line['of']} {t['lessons']}"
            # An invoice sent before the percentage was stored says 10, which is what it was.
            percent = line.get("percent", 10)
            label += f", {t['discount'].format(percent=percent)})" if line["discounted"] else ")"
        if line.get("instrument"):
            label += f": {line['instrument']}"
            if line.get("discounted") and line.get("percent"):
                label += f" ({t['discount'].format(percent=line['percent'])})"
        rows.append(f"<tr><td>{escape(label)}</td><td>{line['amount']} CZK</td></tr>")
    facts = [
        (t["issued"], invoice.issued_on.strftime("%d.%m.%Y")),
        (t["due"], invoice.due_on.strftime("%d.%m.%Y")),
        (t["term"], shot["term"]),
        (t["account"], school["bank_account"]),
        (t["symbol"], symbol(invoice.number)),
    ]
    listed = "".join(f"<dt>{k}</dt><dd>{escape(str(v))}</dd>" for k, v in facts)
    return f"""<!doctype html>
<html lang="{language}"><head><meta charset="utf-8">
<title>{t["title"]} {invoice.number}</title>
<style>body{{font-family:sans-serif;max-width:42rem;margin:2rem auto;padding:0 1rem}}
table{{width:100%;border-collapse:collapse}}td,th{{border-bottom:1px solid #ccc;padding:.4rem;
text-align:left}}td:last-child,th:last-child{{text-align:right;white-space:nowrap}}
dt{{float:left;clear:left;width:12rem}}@media print{{body{{margin:0}}}}</style></head><body>
<h1>{t["title"]} {invoice.number}</h1>
<p><strong>{escape(school["name"])}</strong><br>{escape(school["address"])}<br>
{t["company"]}: {escape(school["company_id"])}</p>
<p>{t["to"]}: {escape(", ".join(shot["family"]))}</p>
<dl>{listed}</dl>
<table><thead><tr><th>{t["what"]}</th><th>{t["amount"]}</th></tr></thead>
<tbody>{"".join(rows)}</tbody>
<tfoot><tr><th>{t["total"]}</th><th>{invoice.total} CZK</th></tr></tfoot></table>
</body></html>"""
