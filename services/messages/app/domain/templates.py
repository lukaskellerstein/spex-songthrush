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
}


def render(topic: str, language: str, values: dict[str, object]) -> tuple[str, str]:
    subject, body = TEMPLATES[topic][language if language in ("cs", "en") else "cs"]
    return subject.format(**values), body.format(**values)
