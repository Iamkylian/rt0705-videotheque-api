"""Security audit trail helpers (D28). Never store secrets in audit documents."""

from __future__ import annotations

from typing import Any

from bson import ObjectId
from flask import request
from pymongo.database import Database

from app.security import utc_now

# Retention: 180 days (MongoDB TTL on `date`).
# Aligns with CNIL recommendation n° 2021-122 (security logs: 6 months to 1 year).
AUDIT_TTL_SECONDS = 180 * 24 * 60 * 60
JOURNAL_PAGE_SIZE = 20

# Event codes (English values; JSON field name `evenement` stays French per PLAN).
LOGIN_SUCCESS = "login_success"
LOGIN_FAILURE = "login_failure"
LOGOUT = "logout"
TOTP_FAILURE = "totp_failure"
PASSWORD_CHANGE = "password_change"
USER_CREATE = "user_create"
USER_UPDATE = "user_update"
USER_DEACTIVATE = "user_deactivate"
FILM_CREATE = "film_create"
FILM_DELETE = "film_delete"

RESULT_SUCCESS = "success"
RESULT_FAILURE = "failure"

KNOWN_EVENTS = frozenset(
    {
        LOGIN_SUCCESS,
        LOGIN_FAILURE,
        LOGOUT,
        TOTP_FAILURE,
        PASSWORD_CHANGE,
        USER_CREATE,
        USER_UPDATE,
        USER_DEACTIVATE,
        FILM_CREATE,
        FILM_DELETE,
    }
)


def client_ip() -> str | None:
    """Prefer the first X-Forwarded-For hop (set by the frontend), else remote_addr."""
    forwarded = request.headers.get("X-Forwarded-For", "")
    if isinstance(forwarded, str) and forwarded.strip():
        return forwarded.split(",")[0].strip() or None
    remote = request.remote_addr
    return remote or None


def _as_id_str(value: ObjectId | str | None) -> str | None:
    if value is None:
        return None
    return str(value)


def record_audit(
    db: Database,
    *,
    evenement: str,
    resultat: str,
    acteur_id: ObjectId | str | None = None,
    cible: Any = None,
) -> None:
    """Insert one audit row. Callers must never put passwords/tokens in `cible`."""
    db.audit.insert_one(
        {
            "date": utc_now(),
            "evenement": evenement,
            "acteur_id": _as_id_str(acteur_id),
            "cible": cible,
            "ip_source": client_ip(),
            "resultat": resultat,
        }
    )
