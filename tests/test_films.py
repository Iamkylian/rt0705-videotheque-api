"""Film/support catalogue cases (T04–T08, T20, T21)."""

from __future__ import annotations

from bson import ObjectId

from tests.conftest import SAMPLE_FILM, auth_header


def test_t04_user_cannot_create_film(client, user_token, db):
    before = db.films.count_documents({})
    response = client.post(
        "/api/v1/films",
        headers=auth_header(user_token),
        json=SAMPLE_FILM,
    )
    assert response.status_code == 403
    assert db.films.count_documents({}) == before


def test_t05_admin_creates_film(client, admin_token):
    response = client.post(
        "/api/v1/films",
        headers=auth_header(admin_token),
        json=SAMPLE_FILM,
    )
    assert response.status_code == 201
    body = response.get_json()
    assert body["titre"] == "Inception"
    assert body["mon_suivi"] == {"vu": False, "note": None}
    assert len(body["supports"]) == 1
    assert "Location" in response.headers


def test_t06_admin_patch_and_delete_film(client, admin_token, db):
    created = client.post(
        "/api/v1/films",
        headers=auth_header(admin_token),
        json=SAMPLE_FILM,
    ).get_json()
    film_id = created["id"]

    patched = client.patch(
        f"/api/v1/films/{film_id}",
        headers=auth_header(admin_token),
        json={"titre": "Inception Remastered"},
    )
    assert patched.status_code == 200
    assert patched.get_json()["titre"] == "Inception Remastered"

    deleted = client.delete(
        f"/api/v1/films/{film_id}",
        headers=auth_header(admin_token),
    )
    assert deleted.status_code == 204
    assert db.films.find_one({"_id": ObjectId(film_id)}) is None


def test_t07_user_cannot_add_or_delete_support(client, admin_token, user_token):
    film = client.post(
        "/api/v1/films",
        headers=auth_header(admin_token),
        json=SAMPLE_FILM,
    ).get_json()
    film_id = film["id"]
    support_id = film["supports"][0]["id"]

    add = client.post(
        f"/api/v1/films/{film_id}/supports",
        headers=auth_header(user_token),
        json={"type": "numerique", "format": "MKV", "emplacement": "NAS/x.mkv"},
    )
    assert add.status_code == 403

    delete = client.delete(
        f"/api/v1/films/{film_id}/supports/{support_id}",
        headers=auth_header(user_token),
    )
    assert delete.status_code == 403


def test_t08_list_films_pagination(client, admin_token, user_token):
    client.post(
        "/api/v1/films",
        headers=auth_header(admin_token),
        json=SAMPLE_FILM,
    )
    response = client.get(
        "/api/v1/films?page=1&limit=20",
        headers=auth_header(user_token),
    )
    assert response.status_code == 200
    body = response.get_json()
    assert "items" in body and "pagination" in body
    assert body["pagination"]["page"] == 1
    assert body["pagination"]["total"] >= 1


def test_t20_delete_film_removes_suivis(client, admin_token, user_token, db):
    film = client.post(
        "/api/v1/films",
        headers=auth_header(admin_token),
        json=SAMPLE_FILM,
    ).get_json()
    film_id = film["id"]
    client.patch(
        f"/api/v1/films/{film_id}/mon-suivi",
        headers=auth_header(user_token),
        json={"vu": True, "note": 4},
    )
    assert db.suivis.count_documents({}) == 1

    deleted = client.delete(
        f"/api/v1/films/{film_id}",
        headers=auth_header(admin_token),
    )
    assert deleted.status_code == 204
    assert db.suivis.count_documents({}) == 0


def test_t21_cannot_delete_last_support(client, admin_token):
    film = client.post(
        "/api/v1/films",
        headers=auth_header(admin_token),
        json=SAMPLE_FILM,
    ).get_json()
    support_id = film["supports"][0]["id"]
    response = client.delete(
        f"/api/v1/films/{film['id']}/supports/{support_id}",
        headers=auth_header(admin_token),
    )
    assert response.status_code == 409
    assert response.get_json()["error"]["code"] == "LAST_SUPPORT"
