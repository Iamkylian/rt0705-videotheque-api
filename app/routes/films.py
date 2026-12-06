"""Film catalogue endpoints."""

from __future__ import annotations

import math
import re
from typing import Any

from bson import ObjectId
from bson.errors import InvalidId
from flask import Blueprint, g, jsonify, request
from pymongo import ASCENDING, DESCENDING

from app.audit import (
    FILM_CREATE,
    FILM_DELETE,
    RESULT_SUCCESS,
    record_audit,
)
from app.auth import require_auth, require_role
from app.db import get_db
from app.errors import error_response
from app.security import utc_now
from app.serializers import serialize_film, serialize_suivi, serialize_support
from app.validation import (
    validate_film_create,
    validate_film_patch,
    validate_suivi_patch,
    validate_support_create,
    validate_support_patch,
)

bp = Blueprint("films", __name__, url_prefix="/api/v1/films")

_OBJECT_ID_RE = re.compile(r"^[0-9a-fA-F]{24}$")
_SORT_MAP = {
    "titre_asc": [("titre", ASCENDING)],
    "titre_desc": [("titre", DESCENDING)],
    "annee_asc": [("annee", ASCENDING)],
    "annee_desc": [("annee", DESCENDING)],
    "cree_le_desc": [("cree_le", DESCENDING)],
}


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


def _load_mon_suivi(db, user_id: ObjectId, film_id: ObjectId) -> dict | None:
    return db.suivis.find_one({"utilisateur_id": user_id, "film_id": film_id})


def _escape_regex(value: str) -> str:
    return re.escape(value)


def _parse_bool(raw: str | None) -> bool | None:
    if raw is None:
        return None
    lowered = raw.strip().lower()
    if lowered in {"true", "1"}:
        return True
    if lowered in {"false", "0"}:
        return False
    return None


@bp.route("", methods=["GET"], strict_slashes=False)
@require_auth
def list_films():
    db = get_db()
    user_id = g.current_user["_id"]
    details: list[dict[str, Any]] = []

    q = request.args.get("q")
    if q is not None and len(q) > 100:
        details.append({"field": "q", "issue": "too_long"})

    genre = request.args.get("genre")
    type_support = request.args.get("type_support")
    if type_support is not None and type_support not in {"physique", "numerique"}:
        details.append({"field": "type_support", "issue": "invalid"})

    sort_key = request.args.get("sort", "cree_le_desc")
    if sort_key not in _SORT_MAP:
        details.append({"field": "sort", "issue": "invalid"})

    vu_raw = request.args.get("vu")
    vu_filter = None
    if vu_raw is not None:
        vu_filter = _parse_bool(vu_raw)
        if vu_filter is None:
            details.append({"field": "vu", "issue": "invalid"})

    def _parse_int_arg(name: str) -> int | None:
        raw = request.args.get(name)
        if raw is None:
            return None
        try:
            return int(raw)
        except ValueError:
            details.append({"field": name, "issue": "invalid"})
            return None

    annee_min = _parse_int_arg("annee_min")
    annee_max = _parse_int_arg("annee_max")
    page = _parse_int_arg("page")
    limit = _parse_int_arg("limit")
    if page is None and request.args.get("page") is None:
        page = 1
    if limit is None and request.args.get("limit") is None:
        limit = 20
    if page is not None and page < 1:
        details.append({"field": "page", "issue": "invalid"})
    if limit is not None and (limit < 1 or limit > 100):
        details.append({"field": "limit", "issue": "invalid"})

    if details:
        return error_response(400, "BAD_REQUEST", "Paramètres invalides", details=details)

    assert page is not None and limit is not None

    query: dict[str, Any] = {}
    and_clauses: list[dict[str, Any]] = []

    if q:
        pattern = _escape_regex(q)
        and_clauses.append(
            {
                "$or": [
                    {"titre": {"$regex": pattern, "$options": "i"}},
                    {"realisateur": {"$regex": pattern, "$options": "i"}},
                    {"synopsis": {"$regex": pattern, "$options": "i"}},
                ]
            }
        )
    if genre:
        query["genres"] = genre
    if annee_min is not None or annee_max is not None:
        annee_q: dict[str, Any] = {}
        if annee_min is not None:
            annee_q["$gte"] = annee_min
        if annee_max is not None:
            annee_q["$lte"] = annee_max
        query["annee"] = annee_q
    if type_support:
        query["supports.type"] = type_support

    if vu_filter is not None:
        suivis = list(
            db.suivis.find(
                {"utilisateur_id": user_id, "vu": True},
                {"film_id": 1},
            )
        )
        vu_true_ids = [s["film_id"] for s in suivis]
        if vu_filter is True:
            query["_id"] = {"$in": vu_true_ids}
        else:
            query["_id"] = {"$nin": vu_true_ids}

    if and_clauses:
        query["$and"] = and_clauses

    total = db.films.count_documents(query)
    pages = math.ceil(total / limit) if total else 0
    cursor = (
        db.films.find(query)
        .sort(_SORT_MAP[sort_key])
        .skip((page - 1) * limit)
        .limit(limit)
    )
    films = list(cursor)
    film_ids = [f["_id"] for f in films]
    suivis_map = {
        s["film_id"]: s
        for s in db.suivis.find(
            {"utilisateur_id": user_id, "film_id": {"$in": film_ids}}
        )
    }

    items = [serialize_film(f, suivis_map.get(f["_id"])) for f in films]
    return jsonify(
        {
            "items": items,
            "pagination": {
                "page": page,
                "limit": limit,
                "total": total,
                "pages": pages,
            },
        }
    )


@bp.get("/<film_id>")
@require_auth
def get_film(film_id: str):
    oid = _parse_object_id(film_id)
    if oid is None:
        return error_response(400, "BAD_REQUEST", "Identifiant invalide")

    db = get_db()
    doc = db.films.find_one({"_id": oid})
    if doc is None:
        return error_response(404, "NOT_FOUND", "Film introuvable")

    suivi = _load_mon_suivi(db, g.current_user["_id"], oid)
    return jsonify(serialize_film(doc, suivi)), 200


@bp.route("", methods=["POST"], strict_slashes=False)
@require_role("admin")
def create_film():
    payload, err = _require_json_object()
    if err is not None:
        return err

    doc, details = validate_film_create(payload)
    if details:
        return error_response(
            422,
            "VALIDATION_ERROR",
            "Validation échouée",
            details=details,
        )

    db = get_db()
    result = db.films.insert_one(doc)
    created = db.films.find_one({"_id": result.inserted_id})
    record_audit(
        db,
        evenement=FILM_CREATE,
        resultat=RESULT_SUCCESS,
        acteur_id=g.current_user["_id"],
        cible={"film_id": str(created["_id"]), "titre": created.get("titre")},
    )
    body = serialize_film(created, None)
    response = jsonify(body)
    response.status_code = 201
    response.headers["Location"] = f"/api/v1/films/{created['_id']}"
    return response


@bp.patch("/<film_id>")
@require_role("admin")
def patch_film(film_id: str):
    oid = _parse_object_id(film_id)
    if oid is None:
        return error_response(400, "BAD_REQUEST", "Identifiant invalide")

    payload, err = _require_json_object()
    if err is not None:
        return err

    db = get_db()
    existing = db.films.find_one({"_id": oid})
    if existing is None:
        return error_response(404, "NOT_FOUND", "Film introuvable")

    updated, details = validate_film_patch(payload, existing)
    if details:
        return error_response(
            422,
            "VALIDATION_ERROR",
            "Validation échouée",
            details=details,
        )

    db.films.replace_one({"_id": oid}, {**updated, "_id": oid})
    doc = db.films.find_one({"_id": oid})
    suivi = _load_mon_suivi(db, g.current_user["_id"], oid)
    return jsonify(serialize_film(doc, suivi)), 200


@bp.delete("/<film_id>")
@require_role("admin")
def delete_film(film_id: str):
    oid = _parse_object_id(film_id)
    if oid is None:
        return error_response(400, "BAD_REQUEST", "Identifiant invalide")

    db = get_db()
    existing = db.films.find_one({"_id": oid})
    if existing is None:
        return error_response(404, "NOT_FOUND", "Film introuvable")

    db.films.delete_one({"_id": oid})
    db.suivis.delete_many({"film_id": oid})
    record_audit(
        db,
        evenement=FILM_DELETE,
        resultat=RESULT_SUCCESS,
        acteur_id=g.current_user["_id"],
        cible={"film_id": str(oid), "titre": existing.get("titre")},
    )
    return ("", 204)


def _find_support(film: dict, support_id: str) -> dict | None:
    for support in film.get("supports") or []:
        if support.get("id") == support_id:
            return support
    return None


@bp.post("/<film_id>/supports")
@require_role("admin")
def add_support(film_id: str):
    oid = _parse_object_id(film_id)
    if oid is None:
        return error_response(400, "BAD_REQUEST", "Identifiant invalide")

    payload, err = _require_json_object()
    if err is not None:
        return err

    db = get_db()
    film = db.films.find_one({"_id": oid})
    if film is None:
        return error_response(404, "NOT_FOUND", "Film introuvable")

    supports = list(film.get("supports") or [])
    if len(supports) >= 20:
        return error_response(
            422,
            "VALIDATION_ERROR",
            "Validation échouée",
            details=[{"field": "supports", "issue": "max_items"}],
        )

    support, details = validate_support_create(payload, path="support")
    if details:
        return error_response(
            422,
            "VALIDATION_ERROR",
            "Validation échouée",
            details=details,
        )

    supports.append(support)
    db.films.update_one(
        {"_id": oid},
        {"$set": {"supports": supports, "modifie_le": utc_now()}},
    )
    response = jsonify(serialize_support(support))
    response.status_code = 201
    response.headers["Location"] = (
        f"/api/v1/films/{oid}/supports/{support['id']}"
    )
    return response


@bp.get("/<film_id>/supports/<support_id>")
@require_auth
def get_support(film_id: str, support_id: str):
    oid = _parse_object_id(film_id)
    if oid is None:
        return error_response(400, "BAD_REQUEST", "Identifiant invalide")

    db = get_db()
    film = db.films.find_one({"_id": oid})
    if film is None:
        return error_response(404, "NOT_FOUND", "Film introuvable")

    support = _find_support(film, support_id)
    if support is None:
        return error_response(404, "NOT_FOUND", "Support introuvable")
    return jsonify(serialize_support(support)), 200


@bp.patch("/<film_id>/supports/<support_id>")
@require_role("admin")
def patch_support(film_id: str, support_id: str):
    oid = _parse_object_id(film_id)
    if oid is None:
        return error_response(400, "BAD_REQUEST", "Identifiant invalide")

    payload, err = _require_json_object()
    if err is not None:
        return err

    db = get_db()
    film = db.films.find_one({"_id": oid})
    if film is None:
        return error_response(404, "NOT_FOUND", "Film introuvable")

    supports = list(film.get("supports") or [])
    index = next((i for i, s in enumerate(supports) if s.get("id") == support_id), None)
    if index is None:
        return error_response(404, "NOT_FOUND", "Support introuvable")

    updated, details = validate_support_patch(payload, supports[index])
    if details:
        return error_response(
            422,
            "VALIDATION_ERROR",
            "Validation échouée",
            details=details,
        )

    supports[index] = updated
    db.films.update_one(
        {"_id": oid},
        {"$set": {"supports": supports, "modifie_le": utc_now()}},
    )
    return jsonify(serialize_support(updated)), 200


@bp.delete("/<film_id>/supports/<support_id>")
@require_role("admin")
def delete_support(film_id: str, support_id: str):
    oid = _parse_object_id(film_id)
    if oid is None:
        return error_response(400, "BAD_REQUEST", "Identifiant invalide")

    db = get_db()
    film = db.films.find_one({"_id": oid})
    if film is None:
        return error_response(404, "NOT_FOUND", "Film introuvable")

    supports = list(film.get("supports") or [])
    if not any(s.get("id") == support_id for s in supports):
        return error_response(404, "NOT_FOUND", "Support introuvable")
    if len(supports) <= 1:
        return error_response(
            409,
            "LAST_SUPPORT",
            "Impossible de supprimer le dernier support",
        )

    new_supports = [s for s in supports if s.get("id") != support_id]
    db.films.update_one(
        {"_id": oid},
        {"$set": {"supports": new_supports, "modifie_le": utc_now()}},
    )
    return ("", 204)


@bp.get("/<film_id>/mon-suivi")
@require_auth
def get_mon_suivi(film_id: str):
    oid = _parse_object_id(film_id)
    if oid is None:
        return error_response(400, "BAD_REQUEST", "Identifiant invalide")

    db = get_db()
    film = db.films.find_one({"_id": oid})
    if film is None:
        return error_response(404, "NOT_FOUND", "Film introuvable")

    suivi = _load_mon_suivi(db, g.current_user["_id"], oid)
    return jsonify(serialize_suivi(suivi)), 200


@bp.patch("/<film_id>/mon-suivi")
@require_auth
def patch_mon_suivi(film_id: str):
    oid = _parse_object_id(film_id)
    if oid is None:
        return error_response(400, "BAD_REQUEST", "Identifiant invalide")

    payload, err = _require_json_object()
    if err is not None:
        return err

    db = get_db()
    film = db.films.find_one({"_id": oid})
    if film is None:
        return error_response(404, "NOT_FOUND", "Film introuvable")

    current = _load_mon_suivi(db, g.current_user["_id"], oid)
    merged, details = validate_suivi_patch(payload, current)
    if details:
        return error_response(
            422,
            "VALIDATION_ERROR",
            "Validation échouée",
            details=details,
        )

    now = utc_now()
    db.suivis.update_one(
        {"utilisateur_id": g.current_user["_id"], "film_id": oid},
        {
            "$set": {
                "utilisateur_id": g.current_user["_id"],
                "film_id": oid,
                "vu": merged["vu"],
                "note": merged["note"],
                "modifie_le": now,
            }
        },
        upsert=True,
    )
    return jsonify(serialize_suivi(merged)), 200
