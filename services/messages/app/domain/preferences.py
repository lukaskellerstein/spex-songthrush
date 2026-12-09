"""What a family may turn off (FR-039). Invoices, reminders and sign-in are always sent."""

from collections.abc import Mapping

CHOOSABLE = (
    "offer",
    "cancellation_email",
    "cancellation_sms",
    "makeup_booked",
    "announcement",
    "summer_booked",
    "summer_cancelled",
)


def wanted(topic: str, choices: Mapping[str, bool]) -> bool:
    return topic not in CHOOSABLE or choices.get(topic, True)
