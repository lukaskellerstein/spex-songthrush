"""The email about an offered place, in the family's language (FR-012)."""

from sqlalchemy.orm import Session

from app.domain import families
from app.domain.templates import WEEKDAYS, render
from common.events import Event


def handler(public_url: str):
    def place_offered(session: Session, event: Event) -> None:
        data = event.data
        family = families.contacts_of(session, data["family_id"])
        language = family.language
        subject, body = render(
            "offer",
            language,
            {
                "child": data["child"],
                "course": data[f"course_{language}"],
                "weekday": WEEKDAYS[language][data["weekday"]],
                "start": data["start"],
                "teacher": data["teacher"],
                "link": public_url,
            },
        )
        families.email(session, family, "offer", f"offer-{event.id}", subject, body)

    return place_offered
