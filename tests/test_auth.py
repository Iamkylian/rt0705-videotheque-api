"""Auth-related acceptance cases (T01, T02, T03, T18)."""

from __future__ import annotations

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


def test_t02_login_invalid_credentials_are_generic(client, normal_user):
    bad_email = client.post(
        "/api/v1/auth/login",
        json={"email": "missing@test.local", "mot_de_passe": "user-password-12"},
    )
    bad_password = client.post(
        "/api/v1/auth/login",
        json={"email": "user@test.local", "mot_de_passe": "wrong-password-12"},
    )
    assert bad_email.status_code == 401
    assert bad_password.status_code == 401
    assert bad_email.get_json()["error"]["code"] == "INVALID_CREDENTIALS"
    assert bad_password.get_json()["error"]["code"] == "INVALID_CREDENTIALS"


def test_t02_disabled_account(client, db, normal_user):
    db.utilisateurs.update_one({"_id": normal_user["_id"]}, {"$set": {"actif": False}})
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "user@test.local", "mot_de_passe": "user-password-12"},
    )
    assert response.status_code == 401
    assert response.get_json()["error"]["code"] == "INVALID_CREDENTIALS"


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
