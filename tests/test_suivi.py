"""Personal tracking cases (T09–T13)."""

from __future__ import annotations

from tests.conftest import SAMPLE_FILM, auth_header, create_user_doc, login


def _create_film(client, admin_token: str) -> str:
    response = client.post(
        "/api/v1/films",
        headers=auth_header(admin_token),
        json=SAMPLE_FILM,
    )
    assert response.status_code == 201
    return response.get_json()["id"]


def test_t09_t10_suivi_is_private_per_user(client, db, admin_token, user_token):
    film_id = _create_film(client, admin_token)
    other = create_user_doc(
        db,
        email="other@test.local",
        password="other-password-12",
        role="user",
        nom="Other",
    )
    other_token = login(client, "other@test.local", "other-password-12")

    patched = client.patch(
        f"/api/v1/films/{film_id}/mon-suivi",
        headers=auth_header(user_token),
        json={"vu": True, "note": 5},
    )
    assert patched.status_code == 200
    assert patched.get_json() == {"vu": True, "note": 5}

    film_a = client.get(
        f"/api/v1/films/{film_id}",
        headers=auth_header(user_token),
    ).get_json()
    assert film_a["mon_suivi"] == {"vu": True, "note": 5}

    film_b = client.get(
        f"/api/v1/films/{film_id}",
        headers=auth_header(other_token),
    ).get_json()
    assert film_b["mon_suivi"] == {"vu": False, "note": None}
    assert other["email"] == "other@test.local"


def test_t11_utilisateur_id_in_payload_rejected(client, admin_token, user_token):
    film_id = _create_film(client, admin_token)
    response = client.patch(
        f"/api/v1/films/{film_id}/mon-suivi",
        headers=auth_header(user_token),
        json={"vu": True, "note": 3, "utilisateur_id": "507f1f77bcf86cd799439011"},
    )
    assert response.status_code == 422


def test_t12_vu_false_clears_note(client, admin_token, user_token):
    film_id = _create_film(client, admin_token)
    client.patch(
        f"/api/v1/films/{film_id}/mon-suivi",
        headers=auth_header(user_token),
        json={"vu": True, "note": 5},
    )
    cleared = client.patch(
        f"/api/v1/films/{film_id}/mon-suivi",
        headers=auth_header(user_token),
        json={"vu": False},
    )
    assert cleared.status_code == 200
    assert cleared.get_json() == {"vu": False, "note": None}


def test_t13_note_requires_vu_true(client, admin_token, user_token):
    film_id = _create_film(client, admin_token)
    response = client.patch(
        f"/api/v1/films/{film_id}/mon-suivi",
        headers=auth_header(user_token),
        json={"note": 4},
    )
    assert response.status_code == 422
