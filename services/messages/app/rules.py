"""Texts of the messages, as pure functions (parents get cs or en, PRD A22)."""

from datetime import datetime

from songthrush_common.clock import PRAGUE

_SIGNIN_LINK = {
    "cs": (
        "Přihlášení do Songthrush",
        "Dobrý den, {name},\n\n"
        "pro přihlášení do Songthrush otevřete tento odkaz:\n\n"
        "{url}\n\n"
        "Odkaz lze použít jen jednou a platí do {time} ({date}).\n"
        "Pokud jste o přihlášení nežádali, tento e-mail prosím ignorujte.\n\n"
        "Songthrush\n",
    ),
    "en": (
        "Sign in to Songthrush",
        "Hello {name},\n\n"
        "open this link to sign in to Songthrush:\n\n"
        "{url}\n\n"
        "The link works once and is valid until {time} ({date}).\n"
        "If you did not ask to sign in, please ignore this email.\n\n"
        "Songthrush\n",
    ),
}


def signin_link_email(language: str, name: str, url: str, expires_at: datetime) -> tuple[str, str]:
    """Subject and body; an unknown language gets Czech."""
    subject, body = _SIGNIN_LINK.get(language, _SIGNIN_LINK["cs"])
    local = expires_at.astimezone(PRAGUE)
    return subject, body.format(
        name=" ".join(name.split()),
        url=url,
        time=f"{local:%H:%M}",
        date=f"{local.day}. {local.month}. {local.year}",
    )
