"""Public JSON serializers (never expose secrets)."""

from __future__ import annotations

from datetime import UTC, datetime


def to_iso8601(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def serialize_utilisateur(doc: dict) -> dict:
    return {
        "id": str(doc["_id"]),
        "email": doc["email"],
        "nom_affiche": doc["nom_affiche"],
        "role": doc["role"],
        "actif": bool(doc.get("actif", True)),
        "totp_actif": bool(doc.get("totp_actif", False)),
    }


def serialize_support(doc: dict) -> dict:
    return {
        "id": doc["id"],
        "type": doc["type"],
        "format": doc["format"],
        "emplacement": doc["emplacement"],
    }


def serialize_suivi(doc: dict | None) -> dict:
    if not doc:
        return {"vu": False, "note": None}
    return {
        "vu": bool(doc.get("vu", False)),
        "note": doc.get("note"),
    }


def serialize_audit(doc: dict) -> dict:
    """Public audit row — never includes secrets (none should be stored)."""
    return {
        "id": str(doc["_id"]),
        "date": to_iso8601(doc["date"]),
        "evenement": doc["evenement"],
        "acteur_id": doc.get("acteur_id"),
        "cible": doc.get("cible"),
        "ip_source": doc.get("ip_source"),
        "resultat": doc["resultat"],
    }


def serialize_film(doc: dict, mon_suivi: dict | None = None) -> dict:
    return {
        "id": str(doc["_id"]),
        "titre": doc["titre"],
        "realisateur": doc.get("realisateur"),
        "annee": doc["annee"],
        "genres": list(doc.get("genres") or []),
        "duree_minutes": doc.get("duree_minutes"),
        "synopsis": doc.get("synopsis"),
        "affiche_url": doc.get("affiche_url"),
        "tmdb_id": doc.get("tmdb_id"),
        "backdrop_url": doc.get("backdrop_url"),
        "bande_annonce_youtube": doc.get("bande_annonce_youtube"),
        "supports": [serialize_support(s) for s in (doc.get("supports") or [])],
        "cree_le": to_iso8601(doc["cree_le"]),
        "modifie_le": to_iso8601(doc["modifie_le"]),
        "mon_suivi": serialize_suivi(mon_suivi),
    }
