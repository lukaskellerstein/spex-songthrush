"""A visitor who wants a summer place proves the email address with the same kind of one-time
link, and is then signed in (specs/003-summer-course, research S5)."""

import uuid

from sqlalchemy.orm import Session

from app.db.links import send_link
from common.events import Event


def submitted(public_url: str):
    def summer_signup_submitted(session: Session, event: Event) -> None:
        data = event.data
        send_link(
            session,
            public_url,
            data["email"],
            data["language"],
            signup_id=uuid.UUID(data["signup_id"]),
        )

    return summer_signup_submitted
