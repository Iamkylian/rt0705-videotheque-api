"""Admin TMDB lookup endpoints (enrichment only; token never returned)."""

from __future__ import annotations

from flask import Blueprint, jsonify, request

from app.auth import require_role
from app.errors import error_response
from app.tmdb import TmdbNotFound, TmdbUnavailable, get_movie, search_movies
from app.validation import max_film_year

bp = Blueprint("tmdb", __name__, url_prefix="/api/v1/tmdb")


@bp.get("/recherche")
@require_role("admin")
def recherche():
    q = request.args.get("q")
    if not isinstance(q, str) or not q.strip():
        return error_response(
            400,
            "BAD_REQUEST",
            "Paramètre q requis",
            details=[{"field": "q", "issue": "required"}],
        )

    annee_raw = request.args.get("annee")
    annee: int | None = None
    if annee_raw is not None and annee_raw != "":
        try:
            annee = int(annee_raw)
        except ValueError:
            return error_response(
                400,
                "BAD_REQUEST",
                "Paramètre annee invalide",
                details=[{"field": "annee", "issue": "invalid"}],
            )
        if annee < 1888 or annee > max_film_year():
            return error_response(
                400,
                "BAD_REQUEST",
                "Paramètre annee hors bornes",
                details=[{"field": "annee", "issue": "invalid"}],
            )

    try:
        items = search_movies(q.strip(), year=annee)
    except TmdbUnavailable:
        return error_response(
            503,
            "TMDB_UNAVAILABLE",
            "Service TMDB indisponible",
        )

    return jsonify({"items": items}), 200


@bp.get("/films/<int:tmdb_id>")
@require_role("admin")
def film_detail(tmdb_id: int):
    if tmdb_id < 1:
        return error_response(
            400,
            "BAD_REQUEST",
            "Identifiant TMDB invalide",
            details=[{"field": "tmdb_id", "issue": "invalid"}],
        )

    try:
        body = get_movie(tmdb_id)
    except TmdbNotFound:
        return error_response(
            404,
            "NOT_FOUND",
            "Film TMDB introuvable",
        )
    except TmdbUnavailable:
        return error_response(
            503,
            "TMDB_UNAVAILABLE",
            "Service TMDB indisponible",
        )

    return jsonify(body), 200
