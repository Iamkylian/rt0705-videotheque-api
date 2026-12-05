"""Auth-related acceptance cases (T01, T02, T03, T18, T28)."""

from __future__ import annotations

from datetime import UTC, timedelta
from unittest.mock import patch

from app.routes import auth as auth_routes
from app.security import hash_token
from tests.conftest import auth_header, login


def test_t01_login_user_ok(client, normal_user):
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "user@test.local", "mot_de_passe": "user-password-12"},
    )
    assert response.status_code == 200
    body = response.get_json()
    assert body["token_type"] == "Bearer"
    assert body["access_token"]
    assert body["utilisateur"]["role"] == "user"
    assert "password_hash" not in body["utilisateur"]


def test_t02_login_invalid_credentials_are_generic(client, db, normal_user):
    """Missing user, bad password, and inactive account share the same 401 body."""
    db.utilisateurs.update_one({"_id": normal_user["_id"]}, {"$set": {"actif": False}})
    inactive = client.post(
        "/api/v1/auth/login",
        json={"email": "user@test.local", "mot_de_passe": "user-password-12"},
    )
    db.utilisateurs.update_one({"_id": normal_user["_id"]}, {"$set": {"actif": True}})

    bad_email = client.post(
        "/api/v1/auth/login",
        json={"email": "missing@test.local", "mot_de_passe": "user-password-12"},
    )
    bad_password = client.post(
        "/api/v1/auth/login",
        json={"email": "user@test.local", "mot_de_passe": "wrong-password-12"},
    )

    bodies = [bad_email.get_json(), bad_password.get_json(), inactive.get_json()]
    assert bad_email.status_code == bad_password.status_code == inactive.status_code == 401
    assert bodies[0] == bodies[1] == bodies[2]
    assert bodies[0]["error"]["code"] == "INVALID_CREDENTIALS"
    assert bodies[0]["error"]["message"] == "Identifiants invalides"


def test_t02_dummy_argon2_runs_for_missing_and_inactive(client, db, normal_user):
    """P1-1: missing/inactive paths must still call verify_password on the dummy hash."""
    with patch.object(
        auth_routes,
        "verify_password",
        wraps=auth_routes.verify_password,
    ) as mocked_verify:
        missing = client.post(
            "/api/v1/auth/login",
            json={"email": "missing@test.local", "mot_de_passe": "any-password-12"},
        )
        db.utilisateurs.update_one(
            {"_id": normal_user["_id"]}, {"$set": {"actif": False}}
        )
        inactive = client.post(
            "/api/v1/auth/login",
            json={"email": "user@test.local", "mot_de_passe": "user-password-12"},
        )

    assert missing.status_code == 401
    assert inactive.status_code == 401
    dummy_calls = [
        call
        for call in mocked_verify.call_args_list
        if call.args and call.args[0] == auth_routes._DUMMY_PASSWORD_HASH
    ]
    assert len(dummy_calls) == 2


def test_t03_catalogue_without_token(client):
    response = client.get("/api/v1/films")
    assert response.status_code == 401


def test_t18_logout_then_reuse_token(client, user_token):
    me = client.get("/api/v1/auth/me", headers=auth_header(user_token))
    assert me.status_code == 200

    logout = client.post("/api/v1/auth/logout", headers=auth_header(user_token))
    assert logout.status_code == 204

    me_again = client.get("/api/v1/auth/me", headers=auth_header(user_token))
    assert me_again.status_code == 401


def test_t28_expired_session_returns_401(client, db, normal_user, monkeypatch):
    """T28: expired session document still present → 401 on authenticated routes.

    mongomock deletes TTL docs eagerly, unlike real MongoDB (TTL runs ~every 60s).
    Advance app clock past expire_le so the row remains while auth rejects it.
    """
    from app import auth as auth_module

    token = login(client, "user@test.local", "user-password-12")
    session = db.sessions.find_one({"token_hash": hash_token(token)})
    assert session is not None

    after_expiry = session["expire_le"] + timedelta(seconds=1)
    if after_expiry.tzinfo is None:
        after_expiry = after_expiry.replace(tzinfo=UTC)
    monkeypatch.setattr(auth_module, "utc_now", lambda: after_expiry)

    response = client.get("/api/v1/auth/me", headers=auth_header(token))
    assert response.status_code == 401
    assert response.get_json()["error"]["code"] == "UNAUTHORIZED"
    assert db.sessions.find_one({"token_hash": hash_token(token)}) is not None
