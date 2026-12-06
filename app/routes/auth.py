"""Authentication endpoints: login, MFA TOTP, me, logout."""

from __future__ import annotations

from datetime import UTC

from flask import Blueprint, g, jsonify, request

from app.audit import (
    LOGIN_FAILURE,
    LOGIN_SUCCESS,
    LOGOUT,
    RESULT_FAILURE,
    RESULT_SUCCESS,
    TOTP_FAILURE,
    record_audit,
)
from app.auth import require_auth
from app.db import get_db
from app.errors import error_response
from app.security import (
    generate_access_token,
    hash_password,
    hash_token,
    mfa_expiry,
    session_expiry,
    utc_now,
    verify_password,
)
from app.serializers import serialize_utilisateur, to_iso8601
from app.totp_service import (
    MFA_MAX_FAILURES,
    TotpConfigError,
    decrypt_secret,
    verify_code,
)

bp = Blueprint("auth", __name__, url_prefix="/api/v1/auth")

# Computed once at import so missing/inactive logins still pay Argon2 (D23).
_DUMMY_PASSWORD_HASH = hash_password("timing-dummy-not-a-real-password")


def _invalid_credentials():
    return error_response(
        401,
        "INVALID_CREDENTIALS",
        "Identifiants invalides",
    )


def _issue_session(db, user):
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
    record_audit(
        db,
        evenement=LOGIN_SUCCESS,
        resultat=RESULT_SUCCESS,
        acteur_id=user["_id"],
        cible={"email": user.get("email")},
    )
    return {
        "access_token": token,
        "token_type": "Bearer",
        "expire_le": to_iso8601(expire_le),
        "utilisateur": serialize_utilisateur(user),
    }


def _aware(dt):
    if dt is not None and getattr(dt, "tzinfo", None) is None:
        return dt.replace(tzinfo=UTC)
    return dt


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
        record_audit(
            db,
            evenement=LOGIN_FAILURE,
            resultat=RESULT_FAILURE,
            acteur_id=None if user is None else user["_id"],
            cible={"email": email_norm},
        )
        return _invalid_credentials()
    if not verify_password(user["password_hash"], password):
        record_audit(
            db,
            evenement=LOGIN_FAILURE,
            resultat=RESULT_FAILURE,
            acteur_id=user["_id"],
            cible={"email": email_norm},
        )
        return _invalid_credentials()

    # Admin with TOTP enabled: issue a short-lived MFA challenge (no session yet).
    if user.get("role") == "admin" and user.get("totp_actif"):
        raw_jeton = generate_access_token()
        now = utc_now()
        db.mfa_challenges.insert_one(
            {
                "jeton_hash": hash_token(raw_jeton),
                "utilisateur_id": user["_id"],
                "expire_le": mfa_expiry(now),
                "echecs": 0,
                "cree_le": now,
            }
        )
        return jsonify({"mfa_requis": True, "mfa_jeton": raw_jeton}), 200

    return jsonify(_issue_session(db, user)), 200


@bp.post("/totp")
def verify_totp():
    if not request.is_json:
        return error_response(
            415,
            "UNSUPPORTED_MEDIA_TYPE",
            "Content-Type application/json requis",
        )

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return error_response(400, "BAD_REQUEST", "JSON invalide")

    allowed = {"mfa_jeton", "code"}
    unknown = set(payload.keys()) - allowed
    if unknown:
        return error_response(
            422,
            "VALIDATION_ERROR",
            "Champs non autorisés",
            details=[{"field": name, "issue": "unknown"} for name in sorted(unknown)],
        )

    jeton = payload.get("mfa_jeton")
    code = payload.get("code")
    details = []
    if not isinstance(jeton, str) or not jeton.strip():
        details.append({"field": "mfa_jeton", "issue": "required"})
    if not isinstance(code, str) or not code.strip():
        details.append({"field": "code", "issue": "required"})
    if details:
        return error_response(
            422,
            "VALIDATION_ERROR",
            "Validation échouée",
            details=details,
        )

    db = get_db()
    challenge = db.mfa_challenges.find_one({"jeton_hash": hash_token(jeton.strip())})
    if challenge is None:
        return error_response(401, "INVALID_MFA", "Défi MFA invalide ou expiré")

    expire_le = _aware(challenge["expire_le"])
    if expire_le <= utc_now():
        db.mfa_challenges.delete_one({"_id": challenge["_id"]})
        return error_response(401, "INVALID_MFA", "Défi MFA invalide ou expiré")

    user = db.utilisateurs.find_one({"_id": challenge["utilisateur_id"]})
    if (
        user is None
        or not user.get("actif", False)
        or not user.get("totp_actif")
        or not user.get("totp_secret_enc")
    ):
        db.mfa_challenges.delete_one({"_id": challenge["_id"]})
        return error_response(401, "INVALID_MFA", "Défi MFA invalide ou expiré")

    try:
        secret = decrypt_secret(user["totp_secret_enc"])
    except TotpConfigError:
        db.mfa_challenges.delete_one({"_id": challenge["_id"]})
        return error_response(503, "TOTP_UNAVAILABLE", "Configuration TOTP indisponible")

    ok, window = verify_code(
        secret,
        code.strip(),
        last_window=user.get("totp_last_window"),
    )
    if not ok:
        echecs = int(challenge.get("echecs", 0)) + 1
        record_audit(
            db,
            evenement=TOTP_FAILURE,
            resultat=RESULT_FAILURE,
            acteur_id=user["_id"],
            cible={"email": user.get("email")},
        )
        if echecs >= MFA_MAX_FAILURES:
            db.mfa_challenges.delete_one({"_id": challenge["_id"]})
        else:
            db.mfa_challenges.update_one(
                {"_id": challenge["_id"]},
                {"$set": {"echecs": echecs}},
            )
        return error_response(401, "INVALID_TOTP", "Code TOTP invalide")

    db.mfa_challenges.delete_one({"_id": challenge["_id"]})
    db.utilisateurs.update_one(
        {"_id": user["_id"]},
        {"$set": {"totp_last_window": window, "modifie_le": utc_now()}},
    )
    user = db.utilisateurs.find_one({"_id": user["_id"]})
    return jsonify(_issue_session(db, user)), 200


@bp.get("/me")
@require_auth
def me():
    return jsonify(serialize_utilisateur(g.current_user)), 200


@bp.post("/logout")
@require_auth
def logout():
    db = get_db()
    record_audit(
        db,
        evenement=LOGOUT,
        resultat=RESULT_SUCCESS,
        acteur_id=g.current_user["_id"],
        cible={"email": g.current_user.get("email")},
    )
    db.sessions.delete_one({"_id": g.current_session["_id"]})
    return ("", 204)
