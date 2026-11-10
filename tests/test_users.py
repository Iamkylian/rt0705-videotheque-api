"""Admin user-management cases (T14–T17, T26)."""

from __future__ import annotations

from bson import ObjectId

from tests.conftest import auth_header


def test_t14_admin_creates_user(client, admin_token):
    response = client.post(
        "/api/v1/admin/utilisateurs",
        headers=auth_header(admin_token),
        json={
            "email": "newuser@test.local",
            "nom_affiche": "New",
            "mot_de_passe": "newuser-pass-12",
        },
    )
    assert response.status_code == 201
    body = response.get_json()
    assert body["role"] == "user"
    assert body["email"] == "newuser@test.local"
    assert "password_hash" not in body
    assert "mot_de_passe" not in body


def test_t15_user_cannot_create_user(client, user_token):
    response = client.post(
        "/api/v1/admin/utilisateurs",
        headers=auth_header(user_token),
        json={
            "email": "x@test.local",
            "nom_affiche": "X",
            "mot_de_passe": "xxxxxxxx1234",
        },
    )
    assert response.status_code == 403


def test_t16_duplicate_email_conflict(client, admin_token, normal_user):
    response = client.post(
        "/api/v1/admin/utilisateurs",
        headers=auth_header(admin_token),
        json={
            "email": "user@test.local",
            "nom_affiche": "Dup",
            "mot_de_passe": "xxxxxxxx1234",
        },
    )
    assert response.status_code == 409


def test_t17_disable_user_blocks_next_access(client, admin_token, normal_user, user_token):
    user_id = str(normal_user["_id"])
    disabled = client.patch(
        f"/api/v1/admin/utilisateurs/{user_id}",
        headers=auth_header(admin_token),
        json={"actif": False},
    )
    assert disabled.status_code == 200
    assert disabled.get_json()["actif"] is False

    me = client.get("/api/v1/auth/me", headers=auth_header(user_token))
    assert me.status_code == 401

    relogin = client.post(
        "/api/v1/auth/login",
        json={"email": "user@test.local", "mot_de_passe": "user-password-12"},
    )
    assert relogin.status_code == 401


def test_a15_cannot_disable_admin(client, admin_token, admin_user):
    response = client.patch(
        f"/api/v1/admin/utilisateurs/{admin_user['_id']}",
        headers=auth_header(admin_token),
        json={"actif": False},
    )
    assert response.status_code == 403


def test_t26_list_users_has_no_secrets(client, admin_token, normal_user):
    response = client.get(
        "/api/v1/admin/utilisateurs",
        headers=auth_header(admin_token),
    )
    assert response.status_code == 200
    for item in response.get_json()["items"]:
        assert "password_hash" not in item
        assert ObjectId.is_valid(item["id"])
