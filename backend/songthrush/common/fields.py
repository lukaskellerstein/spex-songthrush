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

# A family's courses and money back, from school to billing; see school/billing_feed.py.
BILLING_FACTS = "songthrush.school.billing_facts"

# The oldest unpaid due date of a family, from billing to school: {family_id, oldest_due}.
BILLING_DEBT = "songthrush.billing.family_debt"

# A closed month, from school to billing: {year, month, closed_at, teachers}; see school/months.py.
MONTH_CLOSED = "songthrush.school.month_closed"

# Billing settings for instruments, with no screen to change them. School checks that a
# return keeps no more than the deposit.
RENT_CZK = 900  # for each term
DEPOSIT_CZK = 2000  # once for a rental

# A family that left stops, or comes back: {account_id, stopped}.
FAMILY_ACCESS = "songthrush.school.family_access"
# A family's data is to be deleted in every service: {family_id, account_id}.
FAMILY_DELETED = "songthrush.school.family_deleted"

# Events about accounts, between school and identity.
ACCOUNT_REQUESTED = "songthrush.school.account_requested"  # {account_id, email, name, role}
ACCOUNT_SAVED = "songthrush.identity.account_saved"  # {id, email, name, role, active}
