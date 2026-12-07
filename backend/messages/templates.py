"""The texts parents get, in Czech and English."""

from datetime import date
from typing import Any

WEEKDAYS = {
    "cs": ["v pondělí", "v úterý", "ve středu", "ve čtvrtek", "v pátek", "v sobotu", "v neděli"],
    "en": ["Mondays", "Tuesdays", "Wednesdays", "Thursdays", "Fridays", "Saturdays", "Sundays"],
}
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]
BY = {"cs": {"teacher": "učitel", "school": "škola"},
      "en": {"teacher": "the teacher", "school": "the school"}}

TEMPLATES: dict[str, dict[str, tuple[str, str]]] = {
    "sign_in": {
        "cs": (
            "Přihlášení do Songthrush",
            "Dobrý den,\n\npřihlaste se tímto odkazem:\n{link}\n\n"
            "Odkaz platí 30 minut a jde použít jen jednou.",
        ),
        "en": (
            "Sign in to Songthrush",
            "Hello,\n\nsign in with this link:\n{link}\n\n"
            "The link works once, for 30 minutes.",
        ),
    },
    "offer": {
        "cs": (
            "Nabízíme místo: {student}",
            "Dobrý den,\n\npro žáka {student} máme místo: {course}, {weekday} v {time}, "
            "učí {teacher}, od {start_date}.\n\nPřijměte nebo odmítněte ho po přihlášení:\n"
            "{url}/parent/applications",
        ),
        "en": (
            "A place for {student}",
            "Hello,\n\nwe have a place for {student}: {course}, {weekday} at {time}, "
            "with {teacher}, from {start_date}.\n\nSign in to accept or decline it:\n"
            "{url}/parent/applications",
        ),
    },
    "cancellation": {
        "cs": (
            "Zrušená lekce: {student}, {date}",
            "Dobrý den,\n\nlekce ({course}) žáka {student} dne {date} v {time} se nekoná. "
            "Zrušil ji: {by}. Učitel: {teacher}.\n\n{url}/parent/makeups",
        ),
        "en": (
            "Lesson cancelled: {student}, {date}",
            "Hello,\n\n{student}'s lesson ({course}) on {date} at {time} will not take place. "
            "Cancelled by {by}. Teacher: {teacher}.\n\n{url}/parent/makeups",
        ),
    },
    "cancellation_sms": {
        "cs": ("", "Songthrush: dnes {date} v {time} odpadá lekce, {student} ({course})."),
        "en": ("", "Songthrush: today {date} at {time} the lesson is cancelled, "
                   "{student} ({course})."),
    },
    "makeup": {
        "cs": (
            "Náhradní lekce: {student}, {date}",
            "Dobrý den,\n\nnáhradní lekce pro žáka {student} je rezervovaná na {date} v {time}, "
            "učí {teacher}.",
        ),
        "en": (
            "Make-up lesson booked: {student}, {date}",
            "Hello,\n\na make-up lesson for {student} is booked on {date} at {time}, "
            "with {teacher}.",
        ),
    },
    "reenrolment": {
        "cs": (
            "Pokračuje {student} v dalším pololetí?",
            "Dobrý den,\n\npotvrďte prosím do {deadline}, jestli {student} pokračuje:\n"
            "{url}/parent/next-term",
        ),
        "en": (
            "Does {student} go on next term?",
            "Hello,\n\nplease tell us by {deadline} whether {student} goes on:\n"
            "{url}/parent/next-term",
        ),
    },
    "reenrolment_unpaid": {
        "cs": (
            "Pokračuje {student} v dalším pololetí?",
            "Dobrý den,\n\nmáte fakturu více než 30 dní po splatnosti. Pokračování lze potvrdit "
            "až po jejím zaplacení:\n{url}/parent/invoices\n\n"
            "Nejdříve je tedy potřeba zaplatit a potom do {deadline} potvrdit, že {student} "
            "pokračuje:\n{url}/parent/next-term",
        ),
        "en": (
            "Does {student} go on next term?",
            "Hello,\n\nan invoice of yours is more than 30 days overdue. You can confirm only "
            "after paying it:\n{url}/parent/invoices\n\n"
            "So please pay first, and then confirm by {deadline} that {student} goes on:\n"
            "{url}/parent/next-term",
        ),
    },
    "invoice": {
        "cs": (
            "Faktura {number}",
            "Dobrý den,\n\nposíláme fakturu {number} na {total} Kč, splatnou {due}.\n"
            "Číslo účtu: {account}\nVariabilní symbol: {vs}\n\n"
            "Kartou ji zaplatíte po přihlášení: {url}/parent/invoices",
        ),
        "en": (
            "Invoice {number}",
            "Hello,\n\nhere is invoice {number} for {total} CZK, due {due}.\n"
            "Bank account: {account}\nVariable symbol: {vs}\n\n"
            "To pay by card, sign in: {url}/parent/invoices",
        ),
    },
    "correction": {
        "cs": (
            "Storno faktury {number}",
            "Dobrý den,\n\nfakturu {number} jsme stornovali opravným dokladem {correction}. "
            "Neplaťte ji.",
        ),
        "en": (
            "Invoice {number} cancelled",
            "Hello,\n\nwe have cancelled invoice {number} with correction document "
            "{correction}. Please do not pay it.",
        ),
    },
    "reminder": {
        "cs": (
            "Upomínka: faktura {number}",
            "Dobrý den,\n\nfaktura {number} na {total} Kč byla splatná {due} a platbu zatím "
            "nevidíme.\nČíslo účtu: {account}\nVariabilní symbol: {vs}\n\n"
            "Kartou ji zaplatíte po přihlášení: {url}/parent/invoices\n\n"
            "Pokud jste už zaplatili, děkujeme a zprávu prosím neřešte.",
        ),
        "en": (
            "Reminder: invoice {number}",
            "Hello,\n\ninvoice {number} for {total} CZK was due on {due} and we have not seen "
            "the payment yet.\nBank account: {account}\nVariable symbol: {vs}\n\n"
            "To pay by card, sign in: {url}/parent/invoices\n\n"
            "If you have already paid, thank you, and please ignore this message.",
        ),
    },
    "summer_booked": {
        "cs": (
            "Letní kurz od {start_date}: {child}",
            "Dobrý den,\n\nmísto na letním kurzu pro dítě {child} je rezervované a zaplacené.\n"
            "Kdy: {start_date} – {end_date}, každý den {from}–{to}.\n"
            "Zaplaceno kartou: {amount} Kč.\n\nRezervaci najdete po přihlášení: {url}/parent",
        ),
        "en": (
            "Summer course from {start_date}: {child}",
            "Hello,\n\n{child}'s place on the summer course is booked and paid.\n"
            "When: {start_date} to {end_date}, every day {from}–{to}.\n"
            "Paid by card: {amount} CZK.\n\nSign in to see the booking: {url}/parent",
        ),
    },
    "summer_cancelled": {
        "cs": (
            "Letní kurz od {start_date} je zrušen",
            "Dobrý den,\n\nletní kurz {start_date} – {end_date} jsme zrušili, protože se "
            "nepřihlásilo dost dětí. Částku {amount} Kč za dítě {child} vracíme na vaši kartu.",
        ),
        "en": (
            "The summer course from {start_date} is cancelled",
            "Hello,\n\nwe have cancelled the summer course of {start_date} to {end_date}, "
            "because too few children booked. We are sending {amount} CZK for {child} back to "
            "your card.",
        ),
    },
    "summer_booking_cancelled": {
        "cs": (
            "Zrušená rezervace letního kurzu: {child}",
            "Dobrý den,\n\nrezervaci dítěte {child} na letní kurz {start_date} – {end_date} "
            "jsme zrušili. Částku {amount} Kč vracíme na vaši kartu.",
        ),
        "en": (
            "Summer course booking cancelled: {child}",
            "Hello,\n\nwe have cancelled {child}'s booking for the summer course of "
            "{start_date} to {end_date}. We are sending {amount} CZK back to your card.",
        ),
    },
    "summer_no_place": {
        "cs": (
            "Letní kurz od {start_date} je plný",
            "Dobrý den,\n\nvaše platba za dítě {child} přišla pozdě a letní kurz "
            "{start_date} – {end_date} je už plný. Částku {amount} Kč vracíme na vaši kartu.",
        ),
        "en": (
            "The summer course from {start_date} is full",
            "Hello,\n\nyour payment for {child} came too late and the summer course of "
            "{start_date} to {end_date} is already full. We are sending {amount} CZK back to "
            "your card.",
        ),
    },
    # The office writes these itself.
    "broadcast": {"cs": ("{subject}", "{body}"), "en": ("{subject}", "{body}")},
}


def long_date(iso: str, language: str) -> str:
    day = date.fromisoformat(iso)
    if language == "en":
        return f"{day.day} {MONTHS[day.month - 1]} {day.year}"
    return f"{day.day}. {day.month}. {day.year}"


def render(template: str, language: str, params: dict[str, Any]) -> tuple[str, str]:
    language = "en" if language == "en" else "cs"
    values = dict(params)
    for key in ("date", "start_date", "end_date", "deadline", "due"):
        if key in values:
            values[key] = long_date(values[key], language)
    if "weekday" in values:
        values["weekday"] = WEEKDAYS[language][values["weekday"]]
    if "by" in values:
        values["by"] = BY[language][values["by"]]
    if f"course_{language}" in values:
        values["course"] = values[f"course_{language}"]
    subject, body = TEMPLATES[template][language]
    # str.format puts the values in as they are; braces inside them stay braces.
    return subject.format(**values), body.format(**values)
