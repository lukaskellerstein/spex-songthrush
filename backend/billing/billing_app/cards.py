"""Card payments behind one interface. Only the test provider exists: it runs offline and
moves no money. A real provider implements the same three methods."""
from typing import Protocol

from st_common.config import env
from st_common.errors import AppError


class CardProvider(Protocol):
    name: str

    def start(self, session_id: str, amount: int, description: str) -> str:
        """Begin a payment; returns the address to send the payer to."""
        ...

    def paid(self, session_id: str, callback: dict) -> bool:
        """Check what the provider reports about a payment. True only if the money was taken."""
        ...

    def refund(self, session_id: str, amount: int) -> None:
        """Send the money of a payment back to the card; raises if it could not. Asked again
        for the same payment, it must not pay twice."""
        ...


class TestCardProvider:
    name = "test"

    def start(self, session_id: str, amount: int, description: str) -> str:
        return f"/pay/test/{session_id}"

    def paid(self, session_id: str, callback: dict) -> bool:
        return callback.get("outcome") == "pay"

    def refund(self, session_id: str, amount: int) -> None:
        pass  # no money was taken


def provider() -> CardProvider:
    name = env("CARD_PROVIDER", "test")
    if name == "test":
        return TestCardProvider()
    raise AppError("no_card_provider", 503)
