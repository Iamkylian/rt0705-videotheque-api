"""Validation helpers for film payloads."""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime
from typing import Any

PHYSIC_FORMATS = {"DVD", "Blu-ray", "Blu-ray 4K", "VHS", "Autre"}
NUMERIC_FORMATS = {"MP4", "MKV", "AVI", "Autre"}
FILM_CREATE_FIELDS = {
    "titre",
    "realisateur",
    "annee",
    "genres",
    "duree_minutes",
    "synopsis",
    "affiche_url",
    "tmdb_id",
    "backdrop_url",
    "bande_annonce_youtube",
    "supports",
}
FILM_PATCH_FIELDS = FILM_CREATE_FIELDS - {"supports"}
HTTPS_RE = re.compile(r"^https://")
YOUTUBE_KEY_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")


def max_film_year(now: datetime | None = None) -> int:
    base = now or datetime.now(UTC)
    return base.year + 2


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def validate_support_create(raw: Any, path: str = "supports") -> tuple[dict | None, list]:
    details: list = []
    if not isinstance(raw, dict):
        return None, [{"field": path, "issue": "must_be_object"}]

    allowed = {"type", "format", "emplacement"}
    unknown = set(raw.keys()) - allowed
    for name in sorted(unknown):
        details.append({"field": f"{path}.{name}", "issue": "unknown"})

    support_type = raw.get("type")
    fmt = raw.get("format")
    emplacement = raw.get("emplacement")

    if support_type not in {"physique", "numerique"}:
        details.append({"field": f"{path}.type", "issue": "invalid"})
    if not isinstance(fmt, str):
        details.append({"field": f"{path}.format", "issue": "invalid"})
    elif support_type == "physique" and fmt not in PHYSIC_FORMATS:
        details.append({"field": f"{path}.format", "issue": "invalid_for_physique"})
    elif support_type == "numerique" and fmt not in NUMERIC_FORMATS:
        details.append({"field": f"{path}.format", "issue": "invalid_for_numerique"})

    if not isinstance(emplacement, str) or not (1 <= len(emplacement) <= 255):
        details.append({"field": f"{path}.emplacement", "issue": "invalid"})

    if details:
        return None, details

    return {
        "id": str(uuid.uuid4()),
        "type": support_type,
        "format": fmt,
        "emplacement": emplacement,
    }, []


def validate_film_create(payload: dict) -> tuple[dict | None, list]:
    details: list = []
    unknown = set(payload.keys()) - FILM_CREATE_FIELDS
    for name in sorted(unknown):
        details.append({"field": name, "issue": "unknown"})

    for required in ("titre", "annee", "supports"):
        if required not in payload:
            details.append({"field": required, "issue": "required"})

    titre = payload.get("titre")
    if "titre" in payload and (not isinstance(titre, str) or not (1 <= len(titre) <= 200)):
        details.append({"field": "titre", "issue": "invalid"})

    annee = payload.get("annee")
    if "annee" in payload and (
        not _is_int(annee) or annee < 1888 or annee > max_film_year()
    ):
        details.append({"field": "annee", "issue": "invalid"})

    realisateur = payload.get("realisateur", None)
    if (
        "realisateur" in payload
        and realisateur is not None
        and (not isinstance(realisateur, str) or not (1 <= len(realisateur) <= 120))
    ):
        details.append({"field": "realisateur", "issue": "invalid"})

    genres = payload.get("genres", []) if "genres" in payload else []
    if not isinstance(genres, list) or len(genres) > 8:
        details.append({"field": "genres", "issue": "invalid"})
        genres = []
    else:
        seen: set[str] = set()
        for i, genre in enumerate(genres):
            if not isinstance(genre, str) or not (1 <= len(genre) <= 40):
                details.append({"field": f"genres[{i}]", "issue": "invalid"})
            elif genre in seen:
                details.append({"field": f"genres[{i}]", "issue": "duplicate"})
            else:
                seen.add(genre)

    duree = payload.get("duree_minutes", None)
    if "duree_minutes" in payload and duree is not None and (
        not _is_int(duree) or duree < 1 or duree > 600
    ):
        details.append({"field": "duree_minutes", "issue": "invalid"})

    synopsis = payload.get("synopsis", None)
    if (
        "synopsis" in payload
        and synopsis is not None
        and (not isinstance(synopsis, str) or len(synopsis) > 2000)
    ):
        details.append({"field": "synopsis", "issue": "invalid"})

    affiche = payload.get("affiche_url", None)
    if (
        "affiche_url" in payload
        and affiche is not None
        and (
            not isinstance(affiche, str)
            or len(affiche) > 2048
            or not HTTPS_RE.match(affiche)
        )
    ):
        details.append({"field": "affiche_url", "issue": "invalid"})

    tmdb_id = payload.get("tmdb_id")
    if "tmdb_id" in payload and tmdb_id is not None and (
        not _is_int(tmdb_id) or tmdb_id < 1
    ):
        details.append({"field": "tmdb_id", "issue": "invalid"})

    backdrop = payload.get("backdrop_url")
    if (
        "backdrop_url" in payload
        and backdrop is not None
        and (
            not isinstance(backdrop, str)
            or len(backdrop) > 2048
            or not HTTPS_RE.match(backdrop)
        )
    ):
        details.append({"field": "backdrop_url", "issue": "invalid"})

    youtube = payload.get("bande_annonce_youtube")
    if (
        "bande_annonce_youtube" in payload
        and youtube is not None
        and (not isinstance(youtube, str) or not YOUTUBE_KEY_RE.match(youtube))
    ):
        details.append({"field": "bande_annonce_youtube", "issue": "invalid"})

    supports_out: list[dict] = []
    supports = payload.get("supports")
    if "supports" in payload:
        if not isinstance(supports, list) or not (1 <= len(supports) <= 20):
            details.append({"field": "supports", "issue": "invalid"})
        else:
            for i, item in enumerate(supports):
                support, support_details = validate_support_create(item, path=f"supports[{i}]")
                details.extend(support_details)
                if support is not None:
                    supports_out.append(support)

    if details:
        return None, details

    now = datetime.now(UTC)
    doc = {
        "titre": titre,
        "realisateur": realisateur if "realisateur" in payload else None,
        "annee": annee,
        "genres": list(genres) if isinstance(genres, list) else [],
        "duree_minutes": duree if "duree_minutes" in payload else None,
        "synopsis": synopsis if "synopsis" in payload else None,
        "affiche_url": affiche if "affiche_url" in payload else None,
        "tmdb_id": tmdb_id if "tmdb_id" in payload else None,
        "backdrop_url": backdrop if "backdrop_url" in payload else None,
        "bande_annonce_youtube": youtube if "bande_annonce_youtube" in payload else None,
        "supports": supports_out,
        "cree_le": now,
        "modifie_le": now,
    }
    return doc, []


def validate_film_patch(payload: dict, existing: dict) -> tuple[dict | None, list]:
    details: list = []
    if not payload:
        return None, [{"field": "", "issue": "minProperties"}]

    unknown = set(payload.keys()) - FILM_PATCH_FIELDS
    for name in sorted(unknown):
        details.append({"field": name, "issue": "unknown"})

    merged = {
        "titre": existing["titre"],
        "realisateur": existing.get("realisateur"),
        "annee": existing["annee"],
        "genres": list(existing.get("genres") or []),
        "duree_minutes": existing.get("duree_minutes"),
        "synopsis": existing.get("synopsis"),
        "affiche_url": existing.get("affiche_url"),
        "tmdb_id": existing.get("tmdb_id"),
        "backdrop_url": existing.get("backdrop_url"),
        "bande_annonce_youtube": existing.get("bande_annonce_youtube"),
        "supports": existing.get("supports") or [],
    }

    # Reuse create validation on a synthetic payload after merge.
    for key in FILM_PATCH_FIELDS:
        if key in payload:
            merged[key] = payload[key]

    synthetic = {
        "titre": merged["titre"],
        "realisateur": merged["realisateur"],
        "annee": merged["annee"],
        "genres": merged["genres"],
        "duree_minutes": merged["duree_minutes"],
        "synopsis": merged["synopsis"],
        "affiche_url": merged["affiche_url"],
        "tmdb_id": merged["tmdb_id"],
        "backdrop_url": merged["backdrop_url"],
        "bande_annonce_youtube": merged["bande_annonce_youtube"],
        "supports": [
            {
                "type": s["type"],
                "format": s["format"],
                "emplacement": s["emplacement"],
            }
            for s in merged["supports"]
        ],
    }
    validated, create_details = validate_film_create(synthetic)
    # Keep unknown-field details from patch; strip support-id regeneration noise.
    details.extend(create_details)
    if details:
        # Deduplicate by field+issue
        uniq = []
        seen = set()
        for item in details:
            key = (item.get("field"), item.get("issue"))
            if key not in seen:
                seen.add(key)
                uniq.append(item)
        return None, uniq

    assert validated is not None
    # Preserve existing support IDs (patch does not touch supports).
    validated["supports"] = existing.get("supports") or []
    validated["cree_le"] = existing["cree_le"]
    validated["modifie_le"] = datetime.now(UTC)
    return validated, []


def validate_support_patch(payload: dict, existing: dict) -> tuple[dict | None, list]:
    details: list = []
    if not payload:
        return None, [{"field": "", "issue": "minProperties"}]

    allowed = {"type", "format", "emplacement"}
    unknown = set(payload.keys()) - allowed
    for name in sorted(unknown):
        details.append({"field": name, "issue": "unknown"})

    merged = {
        "type": payload.get("type", existing["type"]),
        "format": payload.get("format", existing["format"]),
        "emplacement": payload.get("emplacement", existing["emplacement"]),
    }
    created, create_details = validate_support_create(merged, path="support")
    details.extend(create_details)
    if details:
        return None, details

    assert created is not None
    created["id"] = existing["id"]
    return created, []


def validate_utilisateur_create(payload: dict) -> tuple[dict | None, list]:
    details: list = []
    allowed = {"email", "nom_affiche", "mot_de_passe"}
    unknown = set(payload.keys()) - allowed
    for name in sorted(unknown):
        details.append({"field": name, "issue": "unknown"})

    for required in ("email", "nom_affiche", "mot_de_passe"):
        if required not in payload:
            details.append({"field": required, "issue": "required"})

    email = payload.get("email")
    if "email" in payload and (
        not isinstance(email, str)
        or "@" not in email.strip()
        or len(email.strip()) > 254
    ):
        details.append({"field": "email", "issue": "invalid"})

    nom = payload.get("nom_affiche")
    if "nom_affiche" in payload and (
        not isinstance(nom, str) or not (1 <= len(nom.strip()) <= 80)
    ):
        details.append({"field": "nom_affiche", "issue": "invalid"})

    password = payload.get("mot_de_passe")
    if "mot_de_passe" in payload and (
        not isinstance(password, str) or len(password) < 12
    ):
        details.append({"field": "mot_de_passe", "issue": "too_short"})

    if details:
        return None, details

    return {
        "email": email.strip().lower(),
        "nom_affiche": nom.strip(),
        "mot_de_passe": password,
    }, []


def validate_utilisateur_patch(payload: dict) -> tuple[dict | None, list]:
    details: list = []
    if not payload:
        return None, [{"field": "", "issue": "minProperties"}]

    allowed = {"nom_affiche", "actif"}
    unknown = set(payload.keys()) - allowed
    for name in sorted(unknown):
        details.append({"field": name, "issue": "unknown"})

    updates: dict = {}
    if "nom_affiche" in payload:
        nom = payload["nom_affiche"]
        if not isinstance(nom, str) or not (1 <= len(nom.strip()) <= 80):
            details.append({"field": "nom_affiche", "issue": "invalid"})
        else:
            updates["nom_affiche"] = nom.strip()

    if "actif" in payload:
        if not isinstance(payload["actif"], bool):
            details.append({"field": "actif", "issue": "invalid"})
        else:
            updates["actif"] = payload["actif"]

    if details:
        return None, details
    if not updates:
        return None, [{"field": "", "issue": "minProperties"}]
    return updates, []


def validate_suivi_patch(payload: dict, current: dict | None) -> tuple[dict | None, list]:
    details: list = []
    if not payload:
        return None, [{"field": "", "issue": "minProperties"}]

    allowed = {"vu", "note"}
    unknown = set(payload.keys()) - allowed
    for name in sorted(unknown):
        details.append({"field": name, "issue": "unknown"})

    base = {"vu": False, "note": None}
    if current:
        base["vu"] = bool(current.get("vu", False))
        base["note"] = current.get("note")

    if "vu" in payload:
        if not isinstance(payload["vu"], bool):
            details.append({"field": "vu", "issue": "invalid"})
        else:
            base["vu"] = payload["vu"]

    if "note" in payload:
        note = payload["note"]
        if note is None:
            base["note"] = None
        elif not _is_int(note) or note < 1 or note > 5:
            details.append({"field": "note", "issue": "invalid"})
        else:
            base["note"] = note

    # Business rules after merge (M08):
    # - a non-null note requires vu=true
    # - setting vu=false clears the note automatically
    if not base["vu"]:
        if "note" in payload and payload.get("note") is not None:
            details.append({"field": "note", "issue": "requires_vu_true"})
        else:
            base["note"] = None

    if details:
        return None, details
    return base, []


def validate_mot_de_passe_change(payload: dict) -> tuple[dict | None, list]:
    details: list = []
    allowed = {"ancien_mot_de_passe", "nouveau_mot_de_passe"}
    unknown = set(payload.keys()) - allowed
    for name in sorted(unknown):
        details.append({"field": name, "issue": "unknown"})

    for required in ("ancien_mot_de_passe", "nouveau_mot_de_passe"):
        if required not in payload:
            details.append({"field": required, "issue": "required"})

    ancien = payload.get("ancien_mot_de_passe")
    if "ancien_mot_de_passe" in payload and (
        not isinstance(ancien, str) or not ancien
    ):
        details.append({"field": "ancien_mot_de_passe", "issue": "invalid"})

    nouveau = payload.get("nouveau_mot_de_passe")
    if "nouveau_mot_de_passe" in payload and (
        not isinstance(nouveau, str) or len(nouveau) < 12
    ):
        details.append({"field": "nouveau_mot_de_passe", "issue": "too_short"})

    if details:
        return None, details
    return {
        "ancien_mot_de_passe": ancien,
        "nouveau_mot_de_passe": nouveau,
    }, []


def validate_compte_suppression(payload: dict) -> tuple[dict | None, list]:
    details: list = []
    allowed = {"mot_de_passe"}
    unknown = set(payload.keys()) - allowed
    for name in sorted(unknown):
        details.append({"field": name, "issue": "unknown"})

    if "mot_de_passe" not in payload:
        details.append({"field": "mot_de_passe", "issue": "required"})

    password = payload.get("mot_de_passe")
    if "mot_de_passe" in payload and (
        not isinstance(password, str) or not password
    ):
        details.append({"field": "mot_de_passe", "issue": "invalid"})

    if details:
        return None, details
    return {"mot_de_passe": password}, []


def validate_admin_password_reset(payload: dict) -> tuple[dict | None, list]:
    details: list = []
    allowed = {"nouveau_mot_de_passe"}
    unknown = set(payload.keys()) - allowed
    for name in sorted(unknown):
        details.append({"field": name, "issue": "unknown"})

    if "nouveau_mot_de_passe" not in payload:
        details.append({"field": "nouveau_mot_de_passe", "issue": "required"})

    password = payload.get("nouveau_mot_de_passe")
    if "nouveau_mot_de_passe" in payload and (
        not isinstance(password, str) or len(password) < 12
    ):
        details.append({"field": "nouveau_mot_de_passe", "issue": "too_short"})

    if details:
        return None, details
    return {"nouveau_mot_de_passe": password}, []
