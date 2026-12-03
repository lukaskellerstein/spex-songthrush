import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    service: str
    database_url: str
    nats_url: str
    public_url: str
    keys_dir: str
    private_keys_dir: str
    journal_dir: str
    outbox_dir: str


def local_database_server() -> str:
    port = os.environ.get("TEST_PG_PORT", "56432")
    return f"postgresql+psycopg://postgres:test@127.0.0.1:{port}"


def local_nats_url() -> str:
    return f"nats://127.0.0.1:{os.environ.get('TEST_NATS_PORT', '56222')}"


def load_settings(service: str) -> Settings:
    env = os.environ.get
    return Settings(
        service=service,
        database_url=env("DATABASE_URL", f"{local_database_server()}/{service}"),
        nats_url=env("NATS_URL", local_nats_url()),
        public_url=env("PUBLIC_URL", "http://localhost:8080"),
        keys_dir=env("KEYS_DIR", "/keys"),
        private_keys_dir=env("PRIVATE_KEYS_DIR", "/keys-private"),
        journal_dir=env("JOURNAL_DIR", "/journal"),
        outbox_dir=env("OUTBOX_DIR", "/outbox"),
    )
