"""Field types that more than one service checks the same way."""

from typing import Annotated

from pydantic import StringConstraints

Email = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"),
]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Phone = Annotated[str, StringConstraints(strip_whitespace=True, max_length=50)]
Clock = Annotated[str, StringConstraints(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]

# Asks messages to send: {kind, account_id, data}; see messages/templates.py.
MESSAGE_REQUESTED = "songthrush.message.requested"
# How to reach a family: {account_id, email, name, phone, language}.
FAMILY_SAVED = "songthrush.school.family_saved"

# Events about accounts, between school and identity.
ACCOUNT_REQUESTED = "songthrush.school.account_requested"  # {account_id, email, name, role}
ACCOUNT_SAVED = "songthrush.identity.account_saved"  # {id, email, name, role, active}
