"""Admin aggregate statistics and catalogue export."""

from __future__ import annotations

from collections import Counter

from flask import Blueprint, jsonify

from app.auth import require_role
from app.db import get_db

bp = Blueprint("admin", __name__, url_prefix="/api/v1/admin")


def _export_film(doc: dict) -> dict:
    """Serialize a film in the films.sample.json / FilmCreate shape."""
    supports = [
        {
            "type": support["type"],
            "format": support["format"],
            "emplacement": support["emplacement"],
        }
        for support in (doc.get("supports") or [])
    ]
    body = {
        "titre": doc["titre"],
        "realisateur": doc.get("realisateur"),
        "annee": doc["annee"],
        "genres": list(doc.get("genres") or []),
        "duree_minutes": doc.get("duree_minutes"),
        "synopsis": doc.get("synopsis"),
        "affiche_url": doc.get("affiche_url"),
        "supports": supports,
    }
    if doc.get("tmdb_id") is not None:
        body["tmdb_id"] = doc["tmdb_id"]
    if doc.get("backdrop_url") is not None:
        body["backdrop_url"] = doc["backdrop_url"]
    if doc.get("bande_annonce_youtube") is not None:
        body["bande_annonce_youtube"] = doc["bande_annonce_youtube"]
    return body


@bp.get("/statistiques")
@require_role("admin")
def statistiques():
    db = get_db()
    films = list(db.films.find())
    actifs = db.utilisateurs.count_documents({"actif": True})
    inactifs = db.utilisateurs.count_documents({"actif": False})

    par_genre: Counter[str] = Counter()
    par_type_support: Counter[str] = Counter()
    par_decennie: Counter[str] = Counter()

    for film in films:
        for genre in film.get("genres") or []:
            if isinstance(genre, str) and genre.strip():
                par_genre[genre.strip()] += 1
        for support in film.get("supports") or []:
            support_type = support.get("type")
            if support_type in {"physique", "numerique"}:
                par_type_support[support_type] += 1
        annee = film.get("annee")
        if isinstance(annee, int):
            decade = str((annee // 10) * 10)
            par_decennie[decade] += 1

    return jsonify(
        {
            "films": len(films),
            "comptes": {"actifs": actifs, "inactifs": inactifs},
            "par_genre": dict(sorted(par_genre.items())),
            "par_type_support": dict(sorted(par_type_support.items())),
            "par_decennie": dict(sorted(par_decennie.items())),
        }
    ), 200


@bp.get("/export/films")
@require_role("admin")
def export_films():
    db = get_db()
    films = db.films.find().sort([("titre", 1), ("annee", 1)])
    return jsonify([_export_film(film) for film in films]), 200
