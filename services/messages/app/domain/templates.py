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
}

WEEKDAYS = {
    "cs": ("pondělí", "úterý", "středa", "čtvrtek", "pátek", "sobota", "neděle"),
    "en": ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"),
}


def render(topic: str, language: str, values: dict[str, object]) -> tuple[str, str]:
    subject, body = TEMPLATES[topic][language if language in ("cs", "en") else "cs"]
    return subject.format(**values), body.format(**values)
