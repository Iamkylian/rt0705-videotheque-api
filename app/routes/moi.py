"""Authenticated self-service endpoints (/api/v1/moi/...)."""

from __future__ import annotations

from collections import Counter

from bson import ObjectId
from flask import Blueprint, g, jsonify, request

from app.audit import PASSWORD_CHANGE, RESULT_SUCCESS, record_audit
from app.auth import require_auth, require_role
from app.db import get_db
from app.errors import error_response
from app.security import hash_password, utc_now, verify_password
from app.serializers import serialize_utilisateur
from app.totp_service import (
    TotpConfigError,
    decrypt_secret,
    encrypt_secret,
    generate_secret,
    provisioning_uri,
    qr_svg,
    verify_code,
)
from app.validation import validate_compte_suppression, validate_mot_de_passe_change

bp = Blueprint("moi", __name__, url_prefix="/api/v1")


def _require_json_object():
    if not request.is_json:
        return None, error_response(
            415,
            "UNSUPPORTED_MEDIA_TYPE",
            "Content-Type application/json requis",
        )
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return None, error_response(400, "BAD_REQUEST", "JSON invalide")
    return payload, None


def _suivi_items_for_user(db, user_id: ObjectId) -> list[dict]:
    items: list[dict] = []
    for suivi in db.suivis.find({"utilisateur_id": user_id}):
        film = db.films.find_one({"_id": suivi["film_id"]})
        if film is None:
            continue
        items.append(
            {
                "film_id": str(film["_id"]),
                "titre": film["titre"],
                "annee": film["annee"],
                "affiche_url": film.get("affiche_url"),
                "vu": bool(suivi.get("vu", False)),
                "note": suivi.get("note"),
            }
        )
    items.sort(key=lambda row: (row["titre"].lower(), row["film_id"]))
    return items


def _is_last_active_admin(db, user: dict) -> bool:
    if user.get("role") != "admin" or not user.get("actif", False):
        return False
    return db.utilisateurs.count_documents({"role": "admin", "actif": True}) <= 1


@bp.get("/moi/suivis")
@require_auth
def list_suivis():
    db = get_db()
    return jsonify({"items": _suivi_items_for_user(db, g.current_user["_id"])}), 200


@bp.get("/moi/statistiques")
@require_auth
def statistiques():
    db = get_db()
    user_id = g.current_user["_id"]
    suivis = list(db.suivis.find({"utilisateur_id": user_id, "vu": True}))
    films_vus = len(suivis)

    notes = [s["note"] for s in suivis if isinstance(s.get("note"), int)]
    note_moyenne = round(sum(notes) / len(notes), 2) if notes else None

    genre_counts: Counter[str] = Counter()
    for suivi in suivis:
        film = db.films.find_one({"_id": suivi["film_id"]})
        if film is None:
            continue
        for genre in film.get("genres") or []:
            if isinstance(genre, str) and genre.strip():
                genre_counts[genre.strip()] += 1

    genre_le_plus_vu = None
    if genre_counts:
        genre_le_plus_vu = min(
            genre_counts.items(),
            key=lambda item: (-item[1], item[0].lower()),
        )[0]

    return jsonify(
        {
            "films_vus": films_vus,
            "note_moyenne": note_moyenne,
            "genre_le_plus_vu": genre_le_plus_vu,
        }
    ), 200


@bp.post("/moi/mot-de-passe")
@require_auth
def change_password():
    payload, err = _require_json_object()
    if err is not None:
        return err

    data, details = validate_mot_de_passe_change(payload)
    if details:
        return error_response(
            422,
            "VALIDATION_ERROR",
            "Validation échouée",
            details=details,
        )

    user = g.current_user
    if not verify_password(user["password_hash"], data["ancien_mot_de_passe"]):
        return error_response(
            401,
            "INVALID_CREDENTIALS",
            "Identifiants invalides",
        )

    db = get_db()
    db.utilisateurs.update_one(
        {"_id": user["_id"]},
        {
            "$set": {
                "password_hash": hash_password(data["nouveau_mot_de_passe"]),
                "modifie_le": utc_now(),
            }
        },
    )
    db.sessions.delete_many(
        {
            "utilisateur_id": user["_id"],
            "_id": {"$ne": g.current_session["_id"]},
        }
    )
    record_audit(
        db,
        evenement=PASSWORD_CHANGE,
        resultat=RESULT_SUCCESS,
        acteur_id=user["_id"],
        cible={"utilisateur_id": str(user["_id"]), "email": user.get("email")},
    )
    return ("", 204)


@bp.get("/moi/export")
@require_auth
def export_rgpd():
    db = get_db()
    return jsonify(
        {
            "utilisateur": serialize_utilisateur(g.current_user),
            "suivis": _suivi_items_for_user(db, g.current_user["_id"]),
        }
    ), 200


@bp.post("/moi/totp/enrolement")
@require_role("admin")
def totp_enrolement():
    """Start TOTP enrollment: store pending secret, return otpauth URI + SVG QR."""
    db = get_db()
    user = g.current_user
    try:
        secret = generate_secret()
        enc = encrypt_secret(secret)
    except TotpConfigError:
        return error_response(503, "TOTP_UNAVAILABLE", "Configuration TOTP indisponible")

    uri = provisioning_uri(secret, user["email"])
    db.utilisateurs.update_one(
        {"_id": user["_id"]},
        {
            "$set": {
                "totp_pending_secret_enc": enc,
                "modifie_le": utc_now(),
            }
        },
    )
    return jsonify({"uri": uri, "qr_svg": qr_svg(uri)}), 200


@bp.post("/moi/totp/activation")
@require_role("admin")
def totp_activation():
    """Confirm enrollment with a TOTP code; promotes pending secret to active."""
    payload, err = _require_json_object()
    if err is not None:
        return err

    allowed = {"code"}
    unknown = set(payload.keys()) - allowed
    if unknown:
        return error_response(
            422,
            "VALIDATION_ERROR",
            "Champs non autorisés",
            details=[{"field": name, "issue": "unknown"} for name in sorted(unknown)],
        )

    code = payload.get("code")
    if not isinstance(code, str) or not code.strip():
        return error_response(
            422,
            "VALIDATION_ERROR",
            "Validation échouée",
            details=[{"field": "code", "issue": "required"}],
        )

    db = get_db()
    user = db.utilisateurs.find_one({"_id": g.current_user["_id"]})
    pending = (user or {}).get("totp_pending_secret_enc")
    if not pending:
        return error_response(
            409,
            "CONFLICT",
            "Aucun enrôlement TOTP en cours",
        )

    try:
        secret = decrypt_secret(pending)
    except TotpConfigError:
        return error_response(503, "TOTP_UNAVAILABLE", "Configuration TOTP indisponible")

    ok, _ = verify_code(secret, code.strip())
    if not ok:
        return error_response(401, "INVALID_TOTP", "Code TOTP invalide")

    # Do not set totp_last_window here: the same code may still be needed
    # for the first MFA login within the current 30s window.
    db.utilisateurs.update_one(
        {"_id": user["_id"]},
        {
            "$set": {
                "totp_secret_enc": pending,
                "totp_actif": True,
                "modifie_le": utc_now(),
            },
            "$unset": {"totp_pending_secret_enc": ""},
        },
    )
    return ("", 204)


@bp.delete("/moi")
@require_auth
def delete_account():
    payload, err = _require_json_object()
    if err is not None:
        return err

    data, details = validate_compte_suppression(payload)
    if details:
        return error_response(
            422,
            "VALIDATION_ERROR",
            "Validation échouée",
            details=details,
        )

    user = g.current_user
    if not verify_password(user["password_hash"], data["mot_de_passe"]):
        return error_response(
            401,
            "INVALID_CREDENTIALS",
            "Identifiants invalides",
        )

    db = get_db()
    if _is_last_active_admin(db, user):
        return error_response(
            409,
            "CONFLICT",
            "Impossible de supprimer le dernier administrateur actif",
        )

    user_id = user["_id"]
    db.suivis.delete_many({"utilisateur_id": user_id})
    db.sessions.delete_many({"utilisateur_id": user_id})
    db.utilisateurs.delete_one({"_id": user_id})
    return ("", 204)
