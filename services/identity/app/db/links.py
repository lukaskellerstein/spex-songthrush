import uuid

from sqlalchemy.orm import Session

from app.db.models import SignInLink, shared
from app.domain import security
from common import clock, events


def send_link(
    session: Session,
    public_url: str,
    email: str,
    language: str,
    *,
    account_id: uuid.UUID | None = None,
    application_id: uuid.UUID | None = None,
    signup_id: uuid.UUID | None = None,
) -> None:
    token = security.new_token()
    expires = clock.now() + security.LINK_LIFETIME
    session.add(
        SignInLink(
            token_hash=security.token_hash(token),
            account_id=account_id,
            application_id=application_id,
            signup_id=signup_id,
            expires_at=expires,
        )
    )
    events.publish(
        session,
        shared,
        "signin_link_requested",
        {
            "email": email,
            "language": language,
            # After "#", the token never reaches a server log.
            "link": f"{public_url}/sign-in/link#token={token}",
            "expires_at": expires.isoformat(),
        },
    )
