"""Authentication endpoints: login, me, logout."""

from __future__ import annotations

from flask import Blueprint, g, jsonify, request

from app.auth import require_auth
from app.db import get_db
from app.errors import error_response
from app.security import (
    generate_access_token,
    hash_password,
    hash_token,
    session_expiry,
    utc_now,
    verify_password,
)
from app.serializers import serialize_utilisateur, to_iso8601

bp = Blueprint("auth", __name__, url_prefix="/api/v1/auth")

# Computed once at import so missing/inactive logins still pay Argon2 (D23).
_DUMMY_PASSWORD_HASH = hash_password("timing-dummy-not-a-real-password")


def _invalid_credentials():
    return error_response(
        401,
        "INVALID_CREDENTIALS",
        "Identifiants invalides",
    )


@bp.post("/login")
def login():
    if not request.is_json:
        return error_response(
            415,
            "UNSUPPORTED_MEDIA_TYPE",
            "Content-Type application/json requis",
        )

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return error_response(400, "BAD_REQUEST", "JSON invalide")

    allowed = {"email", "mot_de_passe"}
    unknown = set(payload.keys()) - allowed
    if unknown:
        return error_response(
            422,
            "VALIDATION_ERROR",
            "Champs non autorisés",
            details=[{"field": name, "issue": "unknown"} for name in sorted(unknown)],
        )

    email = payload.get("email")
    password = payload.get("mot_de_passe")
    details = []
    if not isinstance(email, str) or not email.strip():
        details.append({"field": "email", "issue": "required"})
    if not isinstance(password, str) or not password:
        details.append({"field": "mot_de_passe", "issue": "required"})
    if details:
        return error_response(
            422,
            "VALIDATION_ERROR",
            "Validation échouée",
            details=details,
        )

    email_norm = email.strip().lower()
    db = get_db()
    user = db.utilisateurs.find_one({"email": email_norm})

    # Uniform failure path (A12 / D23): always run Argon2 so response timing
    # cannot distinguish missing user, bad password, or inactive account.
    if user is None or not user.get("actif", False):
        verify_password(_DUMMY_PASSWORD_HASH, password)
        return _invalid_credentials()
    if not verify_password(user["password_hash"], password):
        return _invalid_credentials()

    token = generate_access_token()
    now = utc_now()
    expire_le = session_expiry(now)
    db.sessions.insert_one(
        {
            "utilisateur_id": user["_id"],
            "token_hash": hash_token(token),
            "expire_le": expire_le,
            "cree_le": now,
        }
    )

    body = {
        "access_token": token,
        "token_type": "Bearer",
        "expire_le": to_iso8601(expire_le),
        "utilisateur": serialize_utilisateur(user),
    }
    return jsonify(body), 200


@bp.get("/me")
@require_auth
def me():
    return jsonify(serialize_utilisateur(g.current_user)), 200


@bp.post("/logout")
@require_auth
def logout():
    db = get_db()
    db.sessions.delete_one({"_id": g.current_session["_id"]})
    return ("", 204)
