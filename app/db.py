"""MongoDB accessors and index bootstrap."""

from __future__ import annotations

from flask import current_app, g
from pymongo import ASCENDING, DESCENDING
from pymongo.database import Database
from pymongo.errors import OperationFailure

from app.audit import AUDIT_TTL_SECONDS


def get_db() -> Database:
    if "db" not in g:
        g.db = current_app.extensions["db"]
    return g.db


def ensure_indexes(db: Database) -> None:
    db.utilisateurs.create_index("email", unique=True, name="uniq_email")
    db.suivis.create_index(
        [("utilisateur_id", ASCENDING), ("film_id", ASCENDING)],
        unique=True,
        name="uniq_utilisateur_film",
    )
    db.sessions.create_index("token_hash", unique=True, name="uniq_token_hash")
    try:
        db.sessions.create_index(
            "expire_le",
            expireAfterSeconds=0,
            name="ttl_expire_le",
        )
    except (OperationFailure, TypeError, NotImplementedError):
        # mongomock / some servers may not support TTL the same way
        db.sessions.create_index("expire_le", name="idx_expire_le")
    db.films.create_index("titre", name="idx_titre")
    db.films.create_index("annee", name="idx_annee")
    db.films.create_index("genres", name="idx_genres")

    db.audit.create_index("evenement", name="idx_audit_evenement")
    try:
        db.audit.create_index(
            "date",
            expireAfterSeconds=AUDIT_TTL_SECONDS,
            name="ttl_audit_date",
        )
    except (OperationFailure, TypeError, NotImplementedError):
        # mongomock may not support TTL indexes
        db.audit.create_index([("date", DESCENDING)], name="idx_audit_date")

    db.mfa_challenges.create_index("jeton_hash", unique=True, name="uniq_mfa_jeton_hash")
    try:
        db.mfa_challenges.create_index(
            "expire_le",
            expireAfterSeconds=0,
            name="ttl_mfa_expire_le",
        )
    except (OperationFailure, TypeError, NotImplementedError):
        db.mfa_challenges.create_index("expire_le", name="idx_mfa_expire_le")
