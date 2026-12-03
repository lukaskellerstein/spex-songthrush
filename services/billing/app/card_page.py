"""The fake provider's hosted page: plain HTML, in the family's language."""

import json
from decimal import Decimal
from html import escape

TEXTS = {
    "cs": {
        "title": "Testovací platební brána",
        "note": "Zkušební režim: žádné skutečné peníze se neplatí.",
        "invoice": "Faktura",
        "amount": "K úhradě",
        "card": "Číslo karty",
        "hint": "Platba projde: 4242 4242 4242 4242. Platba bude zamítnuta: 4000 0000 0000 0002.",
        "pay": "Zaplatit",
        "back": "Zpět na fakturu",
        "succeeded": "Zaplaceno. Děkujeme.",
        "declined": "Karta byla zamítnuta. Můžete to zkusit znovu.",
        "card_number_unknown": "Toto není testovací karta.",
        "invoice_paid": "Faktura už je zaplacená.",
        "payment_outdated": "Částka se změnila. Vraťte se na fakturu a začněte platbu znovu.",
        "failed": "Platbu se nepodařilo dokončit. Zkuste to znovu.",
    },
    "en": {
        "title": "Test payment page",
        "note": "Test mode: no real money is paid.",
        "invoice": "Invoice",
        "amount": "To pay",
        "card": "Card number",
        "hint": "Succeeds: 4242 4242 4242 4242. Declines: 4000 0000 0000 0002.",
        "pay": "Pay",
        "back": "Back to the invoice",
        "succeeded": "Paid. Thank you.",
        "declined": "The card was declined. You may try again.",
        "card_number_unknown": "This is not a test card.",
        "invoice_paid": "The invoice is already paid.",
        "payment_outdated": "The amount has changed. Go back to the invoice and start again.",
        "failed": "The payment could not be completed. Try again.",
    },
}

_PAGE = """<!DOCTYPE html>
<html lang="{language}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
body {{ font-family: system-ui, sans-serif; max-width: 24rem; margin: 0 auto; padding: 1rem; }}
input, button {{ font: inherit; width: 100%; box-sizing: border-box; padding: 0.6rem; }}
button {{ margin-top: 0.75rem; }}
</style>
</head>
<body>
<h1>{title}</h1>
<p>{note}</p>
<p>{invoice} <strong>{number}</strong><br>{amount_label}: <strong>{amount}</strong></p>
<form id="pay"{hidden}>
<label for="card">{card}</label>
<input id="card" name="card" inputmode="numeric" autocomplete="off" maxlength="40" required>
<p><small>{hint}</small></p>
<button>{pay}</button>
</form>
<p id="result" role="status">{message}</p>
<p><a href="{back_url}">{back}</a></p>
<script>
const texts = {texts};
const form = document.getElementById("pay");
const result = document.getElementById("result");
form.addEventListener("submit", async (event) => {{
  event.preventDefault();
  const button = form.querySelector("button");
  button.disabled = true;
  let key = "failed";
  try {{
    const response = await fetch(location.pathname, {{
      method: "POST",
      headers: {{ "X-Requested-With": "songthrush", "Content-Type": "application/json" }},
      body: JSON.stringify({{ card_number: form.card.value }}),
    }});
    const body = await response.json();
    key = response.ok ? body.status : body.code;
  }} catch (error) {{}}
  result.textContent = texts[key] || texts.failed;
  if (key === "succeeded" || key === "invoice_paid" || key === "payment_outdated") form.hidden = true;
  button.disabled = false;
}});
</script>
</body>
</html>
"""


def _money(amount: Decimal, language: str) -> str:
    """Written as the web's `formatMoney` writes it."""
    group, point, unit = (",", ".", "CZK") if language == "en" else ("\xa0", ",", "Kč")
    whole, cents = f"{amount:.2f}".split(".")
    grouped = f"{int(whole):,}".replace(",", group)
    fraction = "" if cents == "00" else f"{point}{cents}"
    return f"{grouped}{fraction}\xa0{unit}"


def render(
    language: str, *, number: str, amount: Decimal, back_url: str, problem: str | None
) -> str:
    """`problem` is why it cannot be paid (any more): no form then."""
    texts = TEXTS["en" if language == "en" else "cs"]
    return _PAGE.format(
        language="en" if language == "en" else "cs",
        title=escape(texts["title"]),
        note=escape(texts["note"]),
        invoice=escape(texts["invoice"]),
        number=escape(number),
        amount_label=escape(texts["amount"]),
        amount=escape(_money(amount, language)),
        card=escape(texts["card"]),
        hint=escape(texts["hint"]),
        pay=escape(texts["pay"]),
        hidden=" hidden" if problem else "",
        message=escape(texts[problem]) if problem else "",
        back_url=escape(back_url),
        back=escape(texts["back"]),
        texts=json.dumps(texts, ensure_ascii=False).replace("<", "\\u003c"),
    )
