"""Hashing, tokens and field/file encryption."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from cryptography.fernet import Fernet, MultiFernet

from .config import get_settings

_ph = PasswordHasher()
_DUMMY_HASH = _ph.hash("timing-equaliser")


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(password: str, hashed: str | None) -> bool:
    """Runs the same work for unknown accounts so response time does not reveal them."""
    try:
        ok = _ph.verify(hashed or _DUMMY_HASH, password)
    except (VerificationError, InvalidHashError):
        return False
    return ok and hashed is not None


def new_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def _secret() -> bytes:
    return get_settings().secret_key.get_secret_value().encode()


def keyed_hash(value: str, purpose: str) -> str:
    """HMAC used to store tokens and IPs without keeping the raw value."""
    return hmac.new(_secret(), f"{purpose}:{value}".encode(), hashlib.sha256).hexdigest()


def sign(payload: bytes, secret: str) -> str:
    return hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()


def _fernet() -> MultiFernet:
    settings = get_settings()
    if settings.encryption_keys:
        keys = [k.strip() for k in settings.encryption_keys.get_secret_value().split(",") if k.strip()]
    else:
        keys = [base64.urlsafe_b64encode(hashlib.sha256(b"dd-dev-enc:" + _secret()).digest()).decode()]
    return MultiFernet([Fernet(k) for k in keys])


def encrypt(data: bytes) -> bytes:
    return _fernet().encrypt(data)


def decrypt(data: bytes) -> bytes:
    return _fernet().decrypt(data)
