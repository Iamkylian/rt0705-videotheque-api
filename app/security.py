"""Password hashing (Argon2id) and opaque session tokens."""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

_password_hasher = PasswordHasher()

SESSION_TTL = timedelta(hours=8)
MFA_TTL = timedelta(minutes=5)


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def generate_access_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def session_expiry(now: datetime | None = None) -> datetime:
    base = now or datetime.now(UTC)
    return base + SESSION_TTL


def mfa_expiry(now: datetime | None = None) -> datetime:
    base = now or datetime.now(UTC)
    return base + MFA_TTL


def utc_now() -> datetime:
    return datetime.now(UTC)
