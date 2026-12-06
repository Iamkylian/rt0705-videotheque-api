"""Admin account management endpoints."""

from __future__ import annotations

import re

from bson import ObjectId
from bson.errors import InvalidId
from flask import Blueprint, g, jsonify, request
from pymongo.errors import DuplicateKeyError

from app.audit import (
    PASSWORD_CHANGE,
    RESULT_SUCCESS,
    USER_CREATE,
    USER_DEACTIVATE,
    USER_UPDATE,
    record_audit,
)
from app.auth import require_role
from app.db import get_db
from app.errors import error_response
from app.security import hash_password, utc_now
from app.serializers import serialize_utilisateur
from app.validation import (
    validate_admin_password_reset,
    validate_utilisateur_create,
    validate_utilisateur_patch,
)

bp = Blueprint("admin_users", __name__, url_prefix="/api/v1/admin/utilisateurs")
bp.strict_slashes = False

_OBJECT_ID_RE = re.compile(r"^[0-9a-fA-F]{24}$")


def _parse_object_id(raw: str) -> ObjectId | None:
    if not _OBJECT_ID_RE.match(raw):
        return None
    try:
        return ObjectId(raw)
    except InvalidId:
        return None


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


@bp.route("", methods=["GET"], strict_slashes=False)
@require_role("admin")
def list_users():
    db = get_db()
    users = db.utilisateurs.find().sort("email", 1)
    items = [serialize_utilisateur(u) for u in users]
    return jsonify({"items": items}), 200


@bp.route("", methods=["POST"], strict_slashes=False)
@require_role("admin")
def create_user():
    payload, err = _require_json_object()
    if err is not None:
        return err

    data, details = validate_utilisateur_create(payload)
    if details:
        return error_response(
            422,
            "VALIDATION_ERROR",
            "Validation échouée",
            details=details,
        )

    now = utc_now()
    doc = {
        "email": data["email"],
        "nom_affiche": data["nom_affiche"],
        "role": "user",
        "password_hash": hash_password(data["mot_de_passe"]),
        "actif": True,
        "cree_le": now,
        "modifie_le": now,
    }

    db = get_db()
    try:
        result = db.utilisateurs.insert_one(doc)
    except DuplicateKeyError:
        return error_response(
            409,
            "EMAIL_EXISTS",
            "Un compte existe déjà avec cet e-mail",
        )

    created = db.utilisateurs.find_one({"_id": result.inserted_id})
    record_audit(
        db,
        evenement=USER_CREATE,
        resultat=RESULT_SUCCESS,
        acteur_id=g.current_user["_id"],
        cible={
            "utilisateur_id": str(created["_id"]),
            "email": created.get("email"),
        },
    )
    response = jsonify(serialize_utilisateur(created))
    response.status_code = 201
    response.headers["Location"] = f"/api/v1/admin/utilisateurs/{created['_id']}"
    return response


@bp.patch("/<user_id>")
@require_role("admin")
def patch_user(user_id: str):
    oid = _parse_object_id(user_id)
    if oid is None:
        return error_response(400, "BAD_REQUEST", "Identifiant invalide")

    payload, err = _require_json_object()
    if err is not None:
        return err

    updates, details = validate_utilisateur_patch(payload)
    if details:
        return error_response(
            422,
            "VALIDATION_ERROR",
            "Validation échouée",
            details=details,
        )

    db = get_db()
    user = db.utilisateurs.find_one({"_id": oid})
    if user is None:
        return error_response(404, "NOT_FOUND", "Utilisateur introuvable")

    # A15: do not deactivate admin accounts via this API.
    if user.get("role") == "admin" and updates.get("actif") is False:
        return error_response(
            403,
            "FORBIDDEN",
            "Impossible de désactiver un compte administrateur",
        )

    event = (
        USER_DEACTIVATE
        if updates.get("actif") is False
        else USER_UPDATE
    )
    updates["modifie_le"] = utc_now()
    db.utilisateurs.update_one({"_id": oid}, {"$set": updates})
    updated = db.utilisateurs.find_one({"_id": oid})
    record_audit(
        db,
        evenement=event,
        resultat=RESULT_SUCCESS,
        acteur_id=g.current_user["_id"],
        cible={
            "utilisateur_id": str(oid),
            "email": updated.get("email"),
            "changes": sorted(k for k in updates if k != "modifie_le"),
        },
    )
    return jsonify(serialize_utilisateur(updated)), 200


@bp.post("/<user_id>/mot-de-passe")
@require_role("admin")
def reset_password(user_id: str):
    oid = _parse_object_id(user_id)
    if oid is None:
        return error_response(400, "BAD_REQUEST", "Identifiant invalide")

    payload, err = _require_json_object()
    if err is not None:
        return err

    data, details = validate_admin_password_reset(payload)
    if details:
        return error_response(
            422,
            "VALIDATION_ERROR",
            "Validation échouée",
            details=details,
        )

    db = get_db()
    user = db.utilisateurs.find_one({"_id": oid})
    if user is None:
        return error_response(404, "NOT_FOUND", "Utilisateur introuvable")

    db.utilisateurs.update_one(
        {"_id": oid},
        {
            "$set": {
                "password_hash": hash_password(data["nouveau_mot_de_passe"]),
                "modifie_le": utc_now(),
            }
        },
    )
    db.sessions.delete_many({"utilisateur_id": oid})
    record_audit(
        db,
        evenement=PASSWORD_CHANGE,
        resultat=RESULT_SUCCESS,
        acteur_id=g.current_user["_id"],
        cible={
            "utilisateur_id": str(oid),
            "email": user.get("email"),
            "by_admin": True,
        },
    )
    return ("", 204)
