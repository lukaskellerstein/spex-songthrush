from songthrush_common.config import Settings as CommonSettings

DEV_CARD_CALLBACK_SECRET = "dev-only-card-callback-secret-change-me"


class Settings(CommonSettings):
    service_name: str = "billing"
    # Asked to lock a month and say what was taught in it.
    school_url: str = "http://school:8000"
    # Printed on every invoice, and kept on it as it was on the day of issue.
    school_account_name: str = "Songthrush"
    school_account_number: str = "1000000001/0100"
    # Card payments (AD-9). Only the "fake" provider exists.
    card_provider: str = "fake"
    card_callback_secret: str = DEV_CARD_CALLBACK_SECRET
    # Where the fake provider sends its callback: this service itself.
    card_callback_url: str = "http://127.0.0.1:8000/card/callback"
