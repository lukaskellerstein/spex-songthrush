"""Short-lived signed identity passed from the gateway to the services (research R3)."""

import base64
import json
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from fastapi import Depends, Request

from common import clock
from common.web import ApiError

HEADER = "X-Songthrush-Identity"
LIFETIME_SECONDS = 60
ROLES = ("parent", "teacher", "office", "director")


@dataclass(frozen=True)
class Identity:
    account_id: str
    role: str
    family_id: str | None = None
    teacher_id: str | None = None
    language: str = "cs"

    @property
    def is_office(self) -> bool:
        """The director can do everything the office can (FR-001)."""
        return self.role in ("office", "director")


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def sign(identity: Identity, key: Ed25519PrivateKey) -> str:
    body = asdict(identity) | {"exp": clock.now().timestamp() + LIFETIME_SECONDS}
    payload = json.dumps(body).encode()
    return f"{_b64(payload)}.{_b64(key.sign(payload))}"


def verify(token: str, key: Ed25519PublicKey) -> Identity:
    try:
        payload_text, signature_text = token.split(".")
        payload = _unb64(payload_text)
        key.verify(_unb64(signature_text), payload)
        body = json.loads(payload)
        expires = body.pop("exp")
        identity = Identity(**body)
    except (ValueError, KeyError, TypeError, InvalidSignature) as error:
        raise ApiError(401, "not_signed_in") from error
    if expires < clock.now().timestamp() or identity.role not in ROLES:
        raise ApiError(401, "not_signed_in")
    return identity


def write_keys(public_dir: Path, private_dir: Path) -> None:
    """Creates the key pair once; later calls keep it."""
    private, public = private_dir / "private.pem", public_dir / "public.pem"
    if private.exists() and public.exists():
        return
    public_dir.mkdir(parents=True, exist_ok=True)
    private_dir.mkdir(parents=True, exist_ok=True)
    key = Ed25519PrivateKey.generate()
    private.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    public.write_bytes(
        key.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        )
    )
    private.chmod(0o600)


def load_private_key(directory: Path) -> Ed25519PrivateKey:
    key = serialization.load_pem_private_key((directory / "private.pem").read_bytes(), None)
    assert isinstance(key, Ed25519PrivateKey)
    return key


def load_public_key(directory: Path) -> Ed25519PublicKey:
    key = serialization.load_pem_public_key((directory / "public.pem").read_bytes())
    assert isinstance(key, Ed25519PublicKey)
    return key


def current_identity(request: Request) -> Identity:
    token = request.headers.get(HEADER)
    if not token:
        raise ApiError(401, "not_signed_in")
    return verify(token, request.app.state.public_key)


def require(*roles: str) -> Callable[..., Identity]:
    """Dependency allowing the named roles; "office" includes the director."""
    allowed = set(roles) | ({"director"} if "office" in roles else set())

    def check(identity: Identity = Depends(current_identity)) -> Identity:
        if identity.role not in allowed:
            raise ApiError(403, "forbidden")
        return identity

    return check
