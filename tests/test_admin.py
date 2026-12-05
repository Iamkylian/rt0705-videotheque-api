"""P2-3 admin statistics, catalogue export, password reset."""

from __future__ import annotations

from tests.conftest import SAMPLE_FILM, auth_header, login


def _create_film(client, admin_token: str, **overrides) -> str:
    payload = {**SAMPLE_FILM, **overrides}
    response = client.post(
        "/api/v1/films",
        headers=auth_header(admin_token),
        json=payload,
    )
    assert response.status_code == 201
    return response.get_json()["id"]


def test_admin_statistiques_aggregated(client, db, admin_token, normal_user):
    _create_film(
        client,
        admin_token,
        titre="Film A",
        annee=2010,
        genres=["Action", "Drame"],
        supports=[
            {"type": "physique", "format": "DVD", "emplacement": "A"},
            {"type": "numerique", "format": "MKV", "emplacement": "B"},
        ],
    )
    _create_film(
        client,
        admin_token,
        titre="Film B",
        annee=2015,
        genres=["Action"],
        supports=[{"type": "physique", "format": "Blu-ray", "emplacement": "C"}],
    )
    db.utilisateurs.update_one(
        {"_id": normal_user["_id"]}, {"$set": {"actif": False}}
    )

    response = client.get(
        "/api/v1/admin/statistiques",
        headers=auth_header(admin_token),
    )
    assert response.status_code == 200
    body = response.get_json()
    assert body["films"] == 2
    assert body["comptes"] == {"actifs": 1, "inactifs": 1}
    assert body["par_genre"]["Action"] == 2
    assert body["par_genre"]["Drame"] == 1
    assert body["par_type_support"] == {"numerique": 1, "physique": 2}
    assert body["par_decennie"] == {"2010": 2}
    # No individual notes leaked.
    assert "notes" not in body
    assert "suivis" not in body


def test_admin_statistiques_forbidden_for_user(client, user_token):
    response = client.get(
        "/api/v1/admin/statistiques",
        headers=auth_header(user_token),
    )
    assert response.status_code == 403


def test_admin_export_films(client, admin_token):
    _create_film(
        client,
        admin_token,
        titre="Exportable",
        tmdb_id=42,
        bande_annonce_youtube="dQw4w9WgXcQ",
    )
    response = client.get(
        "/api/v1/admin/export/films",
        headers=auth_header(admin_token),
    )
    assert response.status_code == 200
    body = response.get_json()
    assert isinstance(body, list)
    assert len(body) == 1
    film = body[0]
    assert film["titre"] == "Exportable"
    assert "id" not in film
    assert "cree_le" not in film
    assert film["supports"][0].keys() == {"type", "format", "emplacement"}
    assert film["tmdb_id"] == 42
    assert film["bande_annonce_youtube"] == "dQw4w9WgXcQ"


def test_admin_reset_password_revokes_sessions(
    client, db, admin_token, normal_user, user_token
):
    response = client.post(
        f"/api/v1/admin/utilisateurs/{normal_user['_id']}/mot-de-passe",
        headers=auth_header(admin_token),
        json={"nouveau_mot_de_passe": "reset-password-12"},
    )
    assert response.status_code == 204

    old = client.get("/api/v1/auth/me", headers=auth_header(user_token))
    assert old.status_code == 401

    new_token = login(client, "user@test.local", "reset-password-12")
    me = client.get("/api/v1/auth/me", headers=auth_header(new_token))
    assert me.status_code == 200


def test_admin_reset_password_validation(client, admin_token, normal_user):
    response = client.post(
        f"/api/v1/admin/utilisateurs/{normal_user['_id']}/mot-de-passe",
        headers=auth_header(admin_token),
        json={"nouveau_mot_de_passe": "short"},
    )
    assert response.status_code == 422


def test_admin_reset_password_not_found(client, admin_token):
    response = client.post(
        "/api/v1/admin/utilisateurs/507f1f77bcf86cd799439011/mot-de-passe",
        headers=auth_header(admin_token),
        json={"nouveau_mot_de_passe": "reset-password-12"},
    )
    assert response.status_code == 404
