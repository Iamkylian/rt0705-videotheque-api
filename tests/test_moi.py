"""P2-2 personal space (/api/v1/moi/...)."""

from __future__ import annotations

from app.security import generate_access_token, hash_token, utc_now
from tests.conftest import SAMPLE_FILM, auth_header, create_user_doc, login


def _create_film(client, admin_token: str, **overrides) -> str:
    payload = {**SAMPLE_FILM, **overrides}
    response = client.post(
        "/api/v1/films",
        headers=auth_header(admin_token),
        json=payload,
    )
    assert response.status_code == 201
    return response.get_json()["id"]


def test_moi_suivis_and_statistiques(client, admin_token, user_token):
    film_a = _create_film(client, admin_token, titre="Alpha", genres=["Drame"])
    film_b = _create_film(
        client,
        admin_token,
        titre="Beta",
        genres=["Action", "Drame"],
    )
    client.patch(
        f"/api/v1/films/{film_a}/mon-suivi",
        headers=auth_header(user_token),
        json={"vu": True, "note": 4},
    )
    client.patch(
        f"/api/v1/films/{film_b}/mon-suivi",
        headers=auth_header(user_token),
        json={"vu": True, "note": 2},
    )

    suivis = client.get("/api/v1/moi/suivis", headers=auth_header(user_token))
    assert suivis.status_code == 200
    items = suivis.get_json()["items"]
    assert len(items) == 2
    assert items[0]["titre"] == "Alpha"
    assert items[0]["vu"] is True
    assert items[0]["note"] == 4

    stats = client.get(
        "/api/v1/moi/statistiques", headers=auth_header(user_token)
    )
    assert stats.status_code == 200
    body = stats.get_json()
    assert body["films_vus"] == 2
    assert body["note_moyenne"] == 3.0
    assert body["genre_le_plus_vu"] == "Drame"


def test_moi_endpoints_require_auth(client):
    assert client.get("/api/v1/moi/suivis").status_code == 401
    assert client.get("/api/v1/moi/statistiques").status_code == 401
    assert client.get("/api/v1/moi/export").status_code == 401
    assert client.post("/api/v1/moi/mot-de-passe", json={}).status_code == 401
    assert client.delete("/api/v1/moi", json={}).status_code == 401


def test_moi_change_password_revokes_other_sessions(
    client, db, normal_user, user_token
):
    other_token = generate_access_token()
    db.sessions.insert_one(
        {
            "utilisateur_id": normal_user["_id"],
            "token_hash": hash_token(other_token),
            "expire_le": utc_now(),
            "cree_le": utc_now(),
        }
    )

    response = client.post(
        "/api/v1/moi/mot-de-passe",
        headers=auth_header(user_token),
        json={
            "ancien_mot_de_passe": "user-password-12",
            "nouveau_mot_de_passe": "new-password-12",
        },
    )
    assert response.status_code == 204

    # Current session still valid.
    me = client.get("/api/v1/auth/me", headers=auth_header(user_token))
    assert me.status_code == 200

    # Other session revoked.
    other_me = client.get("/api/v1/auth/me", headers=auth_header(other_token))
    assert other_me.status_code == 401

    # New password works.
    new_token = login(client, "user@test.local", "new-password-12")
    assert new_token


def test_moi_change_password_validation(client, user_token):
    response = client.post(
        "/api/v1/moi/mot-de-passe",
        headers=auth_header(user_token),
        json={
            "ancien_mot_de_passe": "user-password-12",
            "nouveau_mot_de_passe": "short",
            "extra": True,
        },
    )
    assert response.status_code == 422


def test_moi_export_rgpd(client, admin_token, user_token):
    film_id = _create_film(client, admin_token)
    client.patch(
        f"/api/v1/films/{film_id}/mon-suivi",
        headers=auth_header(user_token),
        json={"vu": True, "note": 5},
    )
    response = client.get("/api/v1/moi/export", headers=auth_header(user_token))
    assert response.status_code == 200
    body = response.get_json()
    assert body["utilisateur"]["email"] == "user@test.local"
    assert "password_hash" not in body["utilisateur"]
    assert len(body["suivis"]) == 1
    assert body["suivis"][0]["film_id"] == film_id


def test_moi_delete_account(client, db, admin_token, user_token, normal_user):
    film_id = _create_film(client, admin_token)
    client.patch(
        f"/api/v1/films/{film_id}/mon-suivi",
        headers=auth_header(user_token),
        json={"vu": True, "note": 5},
    )

    response = client.delete(
        "/api/v1/moi",
        headers=auth_header(user_token),
        json={"mot_de_passe": "user-password-12"},
    )
    assert response.status_code == 204
    assert db.utilisateurs.find_one({"_id": normal_user["_id"]}) is None
    assert db.suivis.count_documents({"utilisateur_id": normal_user["_id"]}) == 0
    assert db.sessions.count_documents({"utilisateur_id": normal_user["_id"]}) == 0


def test_moi_delete_last_admin_conflict(client, admin_token, admin_user):
    response = client.delete(
        "/api/v1/moi",
        headers=auth_header(admin_token),
        json={"mot_de_passe": "admin-password-12"},
    )
    assert response.status_code == 409
    assert response.get_json()["error"]["code"] == "CONFLICT"


def test_moi_delete_admin_allowed_when_another_exists(client, db, admin_token):
    create_user_doc(
        db,
        email="admin2@test.local",
        password="admin2-password-12",
        role="admin",
        nom="Admin2",
    )
    response = client.delete(
        "/api/v1/moi",
        headers=auth_header(admin_token),
        json={"mot_de_passe": "admin-password-12"},
    )
    assert response.status_code == 204
    assert db.utilisateurs.find_one({"email": "admin@test.local"}) is None
    assert db.utilisateurs.find_one({"email": "admin2@test.local"}) is not None
