import os
import secrets
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    database_url: str
    session_secret: str
    nats_url: str | None = None
    public_url: str = "http://localhost:8080"
    outbox_dir: str = "outbox"
    cookie_secure: bool = False

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> "Settings":
        secret = env.get("SESSION_SECRET") or shared_secret(Path(env["SESSION_SECRET_FILE"]))
        return cls(
            database_url=env["DATABASE_URL"],
            session_secret=secret,
            nats_url=env.get("NATS_URL"),
            public_url=env.get("PUBLIC_URL", cls.public_url).rstrip("/"),
            outbox_dir=env.get("OUTBOX_DIR", cls.outbox_dir),
            cookie_secure=env.get("COOKIE_SECURE", "") == "true",
        )


def shared_secret(path: Path) -> str:
    """Read the secret that all services share; the first one to start makes it."""
    if not path.exists():
        with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
            handle.write(secrets.token_urlsafe(48))
        try:
            os.link(handle.name, path)  # fails if another service was first
        except FileExistsError:
            pass
        finally:
            os.unlink(handle.name)
    return path.read_text().strip()
