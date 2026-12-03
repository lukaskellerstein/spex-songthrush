"""Texts to parents, in Czech and English (FR-045). {name} fields are filled from the event."""

TEMPLATES: dict[str, dict[str, tuple[str, str]]] = {
    "sign_in": {
        "cs": (
            "Přihlášení do Songthrush",
            "Dobrý den,\n\npřihlásíte se tímto odkazem. Platí 15 minut a funguje jednou:\n\n"
            "{link}\n\nPokud jste o odkaz nežádali, tento e-mail ignorujte.\n",
        ),
        "en": (
            "Sign in to Songthrush",
            "Hello,\n\nsign in with this link. It works once and for 15 minutes:\n\n"
            "{link}\n\nIf you did not ask for it, ignore this email.\n",
        ),
    },
    "offer": {
        "cs": (
            "Nabídka místa pro dítě {child}",
            "Dobrý den,\n\nnabízíme místo v kurzu {course}: {weekday} v {start}, "
            "učí {teacher}.\n\nPřijměte nebo odmítněte ji po přihlášení na\n{link}\n",
        ),
        "en": (
            "A place offered for {child}",
            "Hello,\n\nwe offer a place in {course}: {weekday} at {start}, "
            "teacher {teacher}.\n\nAccept or decline it after signing in at\n{link}\n",
        ),
    },
    "cancellation_email": {
        "cs": ("Zrušená hodina", "Dobrý den,\n\ntyto hodiny se nekonají:\n\n{lessons}\n"),
        "en": ("Lesson cancelled", "Hello,\n\nthese lessons are cancelled:\n\n{lessons}\n"),
    },
    "cancellation_sms": {
        "cs": ("Zrušená hodina", "Songthrush: dnes se nekoná {lessons}"),
        "en": ("Lesson cancelled", "Songthrush: cancelled today: {lessons}"),
    },
    "makeup_booked": {
        "cs": (
            "Náhradní hodina rezervována",
            "Dobrý den,\n\n{child} má náhradní hodinu ({course}) {day} v {start}, učí {teacher}.\n",
        ),
        "en": (
            "Make-up lesson booked",
            "Hello,\n\n{child} has a make-up lesson ({course}) on {day} at {start}, "
            "teacher {teacher}.\n",
        ),
    },
    "invoice": {
        "cs": (
            "Faktura {number}",
            "Dobrý den,\n\nvystavili jsme fakturu {number} na {total} Kč, splatnou {due}. "
            "Variabilní symbol: {symbol}.\nFakturu najdete a kartou zaplatíte po přihlášení na\n"
            "{link}\n",
        ),
        "en": (
            "Invoice {number}",
            "Hello,\n\nwe have issued invoice {number} for {total} CZK, due {due}. "
            "Variable symbol: {symbol}.\nSee it, and pay by card, after signing in at\n{link}\n",
        ),
    },
    "reminder": {
        "cs": (
            "Upomínka: faktura {number}",
            "Dobrý den,\n\nfaktura {number} byla splatná {due} a zbývá zaplatit {total} Kč. "
            "Variabilní symbol: {symbol}.\n{link}\n",
        ),
        "en": (
            "Reminder: invoice {number}",
            "Hello,\n\ninvoice {number} was due on {due} and {total} CZK is still to pay. "
            "Variable symbol: {symbol}.\n{link}\n",
        ),
    },
}

WEEKDAYS = {
    "cs": ("pondělí", "úterý", "středa", "čtvrtek", "pátek", "sobota", "neděle"),
    "en": ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"),
}


def render(topic: str, language: str, values: dict[str, object]) -> tuple[str, str]:
    subject, body = TEMPLATES[topic][language if language in ("cs", "en") else "cs"]
    return subject.format(**values), body.format(**values)
