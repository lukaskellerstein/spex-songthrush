import os
from dataclasses import dataclass


def public_url() -> str:
    """The address parents open, for links in messages."""
    return os.environ.get("PUBLIC_URL", "http://localhost:8080").rstrip("/")


@dataclass(frozen=True)
class Settings:
    service: str
    database_url: str
    internal_secret: str
    nats_url: str = "nats://nats:4222"
    cookie_secure: bool = False
    public_url: str = "http://localhost:8080"
    outbox_dir: str = "/outbox"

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
            public_url=public_url(),
            outbox_dir=os.environ.get("OUTBOX_DIR", "/outbox"),
        )
