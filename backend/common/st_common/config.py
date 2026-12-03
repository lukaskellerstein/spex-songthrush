import os
from pathlib import Path


def env(name: str, default: str | None = None) -> str:
    value = os.environ.get(name, default)
    if value is None:
        raise RuntimeError(f"environment variable {name} is not set")
    return value


def auth_secret() -> str:
    path = os.environ.get("AUTH_SECRET_FILE")
    secret = Path(path).read_text().strip() if path else env("AUTH_SECRET")
    if len(secret) < 32:
        raise RuntimeError("the auth secret must have at least 32 characters")
    return secret


def base_url() -> str:
    return env("BASE_URL", "http://localhost:8080").rstrip("/")
