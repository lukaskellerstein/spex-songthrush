import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    service: str
    database_url: str
    internal_secret: str
    nats_url: str = "nats://nats:4222"
    cookie_secure: bool = False

    @classmethod
    def from_env(cls, service: str) -> "Settings":
        secret = os.environ["INTERNAL_SECRET"]
        if len(secret) < 32:
            raise RuntimeError("INTERNAL_SECRET must have at least 32 characters")
        return cls(
            service=service,
            database_url=os.environ["DATABASE_URL"],
            internal_secret=secret,
            nats_url=os.environ.get("NATS_URL", "nats://nats:4222"),
            cookie_secure=os.environ.get("COOKIE_SECURE", "false").lower() == "true",
        )
