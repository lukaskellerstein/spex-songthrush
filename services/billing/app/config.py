from pydantic import Field

from songthrush_common.config import Settings as CommonSettings

DEV_CARD_CALLBACK_SECRET = "dev-only-card-callback-secret-change-me"


class Settings(CommonSettings):
    service_name: str = "billing"
    # Asked to lock a month and say what was taught in it.
    school_url: str = "http://school:8000"
    # Printed on every invoice, and kept on it as it was on the day of issue.
    school_account_name: str = "Songthrush"
    school_account_number: str = "1000000001/0100"
    # Printed on invoices when set, and kept on them like the account.
    school_address: str = ""
    school_company_id: str = ""
    # Bank rows that pay nothing lose the personal words this long after their upload.
    bank_words_keep_days: int = Field(365, ge=1)
    # Card payments (AD-9): "fake" (offline test mode) or "none" (no cards at all).
    card_provider: str = "fake"
    card_callback_secret: str = DEV_CARD_CALLBACK_SECRET
    # Where the fake provider sends its callback: this service itself.
    card_callback_url: str = "http://127.0.0.1:8000/card/callback"

    @property
    def cards_offered(self) -> bool:
        """Whether families can pay by card at all."""
        return self.card_provider != "none"
