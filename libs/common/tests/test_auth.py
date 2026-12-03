import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from common import auth, clock
from common.web import ApiError, redact

KEY = Ed25519PrivateKey.generate()
PARENT = auth.Identity(account_id="a", role="parent", family_id="f")


def test_round_trip():
    assert auth.verify(auth.sign(PARENT, KEY), KEY.public_key()) == PARENT


def test_expired_token_is_refused(monkeypatch):
    token = auth.sign(PARENT, KEY)
    later = clock.now().timestamp() + auth.LIFETIME_SECONDS + 1
    monkeypatch.setattr(clock, "now", lambda: type("T", (), {"timestamp": lambda _: later})())
    with pytest.raises(ApiError):
        auth.verify(token, KEY.public_key())


@pytest.mark.parametrize("broken", ["", "a.b", "x.y.z"])
def test_garbage_is_refused(broken):
    with pytest.raises(ApiError):
        auth.verify(broken, KEY.public_key())


def test_changed_payload_or_other_key_is_refused():
    payload, signature = auth.sign(PARENT, KEY).split(".")
    other = auth.sign(auth.Identity(account_id="a", role="director"), KEY).split(".")[0]
    with pytest.raises(ApiError):
        auth.verify(f"{other}.{signature}", KEY.public_key())
    with pytest.raises(ApiError):
        auth.verify(f"{payload}.{signature}", Ed25519PrivateKey.generate().public_key())


def test_log_redaction():
    text = redact("mail jana@example.test token=abc123 phone +420 777 123 456")
    assert "jana" not in text and "abc123" not in text and "777" not in text
