"""Bearer-token authentication helpers."""

from __future__ import annotations

from functools import wraps

from bson import ObjectId
from flask import g, request

from app.db import get_db
from app.errors import error_response
from app.security import hash_token, utc_now


def _extract_bearer_token() -> str | None:
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        return None
    token = header[7:].strip()
    return token or None


def load_session_user():
    """Resolve the current user from Authorization Bearer token.

    Returns (user_doc, session_doc) or (None, None).
    """
    token = _extract_bearer_token()
    if not token:
        return None, None

    db = get_db()
    session = db.sessions.find_one({"token_hash": hash_token(token)})
    if session is None:
        return None, None

    expire_le = session["expire_le"]
    if expire_le.tzinfo is None:
        from datetime import timezone

        expire_le = expire_le.replace(tzinfo=timezone.utc)
    if expire_le <= utc_now():
        return None, None

    user = db.utilisateurs.find_one({"_id": ObjectId(session["utilisateur_id"])})
    if user is None or not user.get("actif", False):
        return None, None

    return user, session


def require_auth(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user, session = load_session_user()
        if user is None:
            return error_response(
                401,
                "UNAUTHORIZED",
                "Authentification requise",
            )
        g.current_user = user
        g.current_session = session
        g.access_token_raw = _extract_bearer_token()
        return view(*args, **kwargs)

    return wrapped


def require_role(*roles: str):
    """Require authentication and one of the given roles (e.g. admin)."""

    def decorator(view):
        @wraps(view)
        @require_auth
        def wrapped(*args, **kwargs):
            if g.current_user.get("role") not in roles:
                return error_response(
                    403,
                    "FORBIDDEN",
                    "Accès refusé",
                )
            return view(*args, **kwargs)

        return wrapped

    return decorator
