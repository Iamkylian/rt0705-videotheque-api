"""TOTP helpers: Fernet-sealed secrets, verification, SVG QR codes (D26)."""

from __future__ import annotations

import io
import os
import time

import pyotp
import qrcode
import qrcode.image.svg
from cryptography.fernet import Fernet, InvalidToken

TOTP_ISSUER = "RT0705 Videotheque"
MFA_MAX_FAILURES = 5


class TotpConfigError(RuntimeError):
    """TOTP_ENC_KEY missing or invalid."""


def _fernet() -> Fernet:
    raw = (os.environ.get("TOTP_ENC_KEY") or "").strip()
    if not raw:
        raise TotpConfigError("TOTP_ENC_KEY is not configured")
    try:
        return Fernet(raw.encode("utf-8"))
    except (ValueError, TypeError) as exc:
        raise TotpConfigError("TOTP_ENC_KEY is invalid") from exc


def encrypt_secret(secret: str) -> str:
    return _fernet().encrypt(secret.encode("utf-8")).decode("utf-8")


def decrypt_secret(token: str) -> str:
    try:
        return _fernet().decrypt(token.encode("utf-8")).decode("utf-8")
    except (InvalidToken, ValueError) as exc:
        raise TotpConfigError("cannot decrypt TOTP secret") from exc


def generate_secret() -> str:
    return pyotp.random_base32()


def provisioning_uri(secret: str, email: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(name=email, issuer_name=TOTP_ISSUER)


def qr_svg(uri: str) -> str:
    image = qrcode.make(uri, image_factory=qrcode.image.svg.SvgPathImage)
    buffer = io.BytesIO()
    image.save(buffer)
    return buffer.getvalue().decode("utf-8")


def verify_code(
    secret: str,
    code: str,
    *,
    last_window: int | None = None,
) -> tuple[bool, int | None]:
    """Verify a TOTP code. Returns (ok, window_used). Rejects replay of last_window."""
    if not isinstance(code, str) or not code.strip().isdigit():
        return False, None
    totp = pyotp.TOTP(secret)
    now = int(time.time())
    for offset in (0, -1, 1):
        for_time = now + offset * totp.interval
        window = for_time // totp.interval
        if last_window is not None and window == last_window:
            continue
        if totp.verify(code.strip(), for_time=for_time, valid_window=0):
            return True, window
    return False, None


def current_code(secret: str) -> str:
    """Test helper: current TOTP code for a secret."""
    return pyotp.TOTP(secret).now()
