"""Card payments behind one interface. A real provider replaces FakeCardProvider."""

from typing import Protocol


class CardProvider(Protocol):
    def start(self, payment_id: str, amount: int) -> str:
        """Begin a payment of `amount` CZK. Returns the page to send the parent to, or ""."""
        ...

    def succeeded(self, payment_id: str, answer: str) -> bool:
        """Did the money go through?"""
        ...


class FakeCardProvider:
    """Offline test mode: no card, no network. The parent picks how the payment ends."""

    def start(self, payment_id: str, amount: int) -> str:
        return ""  # no outside page; our own screen shows the two test buttons

    def succeeded(self, payment_id: str, answer: str) -> bool:
        return answer == "success"


provider: CardProvider = FakeCardProvider()
