"""The texts parents get, in Czech and English."""

from typing import Any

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
}


def render(template: str, language: str, params: dict[str, Any]) -> tuple[str, str]:
    subject, body = TEMPLATES[template]["en" if language == "en" else "cs"]
    return subject.format(**params), body.format(**params)
