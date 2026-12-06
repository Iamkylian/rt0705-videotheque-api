"""P3-1 security audit journal."""

from __future__ import annotations

from tests.conftest import SAMPLE_FILM, auth_header, login


def test_login_success_and_failure_are_audited(client, db, normal_user):
    bad = client.post(
        "/api/v1/auth/login",
        json={"email": "user@test.local", "mot_de_passe": "wrong-password-12"},
        headers={"X-Forwarded-For": "10.11.14.77"},
    )
    assert bad.status_code == 401

    ok = client.post(
        "/api/v1/auth/login",
        json={"email": "user@test.local", "mot_de_passe": "user-password-12"},
        headers={"X-Forwarded-For": "10.11.14.77"},
    )
    assert ok.status_code == 200

    failures = list(db.audit.find({"evenement": "login_failure"}))
    successes = list(db.audit.find({"evenement": "login_success"}))
    assert len(failures) == 1
    assert len(successes) == 1
    assert failures[0]["cible"] == {"email": "user@test.local"}
    assert failures[0]["ip_source"] == "10.11.14.77"
    assert successes[0]["resultat"] == "success"
    # Never store the password attempt.
    blob = str(failures[0]) + str(successes[0])
    assert "wrong-password-12" not in blob
    assert "user-password-12" not in blob
    assert "password_hash" not in blob


def test_logout_and_film_events_in_admin_journal(
    client, db, admin_token, user_token
):
    client.post("/api/v1/auth/logout", headers=auth_header(user_token))

    created = client.post(
        "/api/v1/films",
        headers=auth_header(admin_token),
        json=SAMPLE_FILM,
    )
    assert created.status_code == 201
    film_id = created.get_json()["id"]

    deleted = client.delete(
        f"/api/v1/films/{film_id}",
        headers=auth_header(admin_token),
    )
    assert deleted.status_code == 204

    journal = client.get(
        "/api/v1/admin/journal",
        headers=auth_header(admin_token),
    )
    assert journal.status_code == 200
    body = journal.get_json()
    assert "items" in body and "pagination" in body
    events = {item["evenement"] for item in body["items"]}
    assert "logout" in events
    assert "film_create" in events
    assert "film_delete" in events
    dumped = str(body)
    assert "password_hash" not in dumped
    assert "mot_de_passe" not in dumped


def test_admin_journal_filter_and_authz(client, admin_token, user_token):
    login(client, "admin@test.local", "admin-password-12")

    filtered = client.get(
        "/api/v1/admin/journal?evenement=login_success&page=1",
        headers=auth_header(admin_token),
    )
    assert filtered.status_code == 200
    for item in filtered.get_json()["items"]:
        assert item["evenement"] == "login_success"

    forbidden = client.get(
        "/api/v1/admin/journal",
        headers=auth_header(user_token),
    )
    assert forbidden.status_code == 403

    anonymous = client.get("/api/v1/admin/journal")
    assert anonymous.status_code == 401

    bad = client.get(
        "/api/v1/admin/journal?evenement=not_a_real_event",
        headers=auth_header(admin_token),
    )
    assert bad.status_code == 400


def test_user_create_and_deactivate_audited(client, db, admin_token):
    created = client.post(
        "/api/v1/admin/utilisateurs",
        headers=auth_header(admin_token),
        json={
            "email": "audit-user@test.local",
            "nom_affiche": "Audit User",
            "mot_de_passe": "audit-password-12",
        },
    )
    assert created.status_code == 201
    user_id = created.get_json()["id"]

    patched = client.patch(
        f"/api/v1/admin/utilisateurs/{user_id}",
        headers=auth_header(admin_token),
        json={"actif": False},
    )
    assert patched.status_code == 200

    assert db.audit.count_documents({"evenement": "user_create"}) >= 1
    assert db.audit.count_documents({"evenement": "user_deactivate"}) >= 1
