"""P3-2: TOTP enrollment, MFA login, anti-replay, failure lockout."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.totp_service import (
    current_code,
    decrypt_secret,
    encrypt_secret,
    generate_secret,
)
from tests.conftest import auth_header, login


def _enable_totp(db, user) -> str:
    secret = generate_secret()
    db.utilisateurs.update_one(
        {"_id": user["_id"]},
        {
            "$set": {
                "totp_secret_enc": encrypt_secret(secret),
                "totp_actif": True,
            }
        },
    )
    return secret


def test_enrolement_admin_returns_uri_and_svg(client, admin_token, db, admin_user):
    response = client.post(
        "/api/v1/moi/totp/enrolement",
        headers=auth_header(admin_token),
    )
    assert response.status_code == 200, response.get_json()
    body = response.get_json()
    assert body["uri"].startswith("otpauth://totp/")
    assert "<svg" in body["qr_svg"].lower()
    assert "totp_secret" not in body
    assert "secret" not in body

    user = db.utilisateurs.find_one({"_id": admin_user["_id"]})
    assert user.get("totp_pending_secret_enc")
    assert not user.get("totp_actif")


def test_enrolement_forbidden_for_user(client, user_token):
    response = client.post(
        "/api/v1/moi/totp/enrolement",
        headers=auth_header(user_token),
    )
    assert response.status_code == 403


def test_activation_and_mfa_login_flow(client, admin_token, db, admin_user):
    enroll = client.post(
        "/api/v1/moi/totp/enrolement",
        headers=auth_header(admin_token),
    )
    assert enroll.status_code == 200
    user = db.utilisateurs.find_one({"_id": admin_user["_id"]})
    secret = decrypt_secret(user["totp_pending_secret_enc"])

    bad = client.post(
        "/api/v1/moi/totp/activation",
        headers=auth_header(admin_token),
        json={"code": "000000"},
    )
    assert bad.status_code == 401

    ok = client.post(
        "/api/v1/moi/totp/activation",
        headers=auth_header(admin_token),
        json={"code": current_code(secret)},
    )
    assert ok.status_code == 204

    user = db.utilisateurs.find_one({"_id": admin_user["_id"]})
    assert user["totp_actif"] is True
    assert "totp_pending_secret_enc" not in user
    assert user.get("totp_secret_enc")

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@test.local", "mot_de_passe": "admin-password-12"},
    )
    assert login_resp.status_code == 200
    mfa_body = login_resp.get_json()
    assert mfa_body == {"mfa_requis": True, "mfa_jeton": mfa_body["mfa_jeton"]}
    assert "access_token" not in mfa_body

    totp_resp = client.post(
        "/api/v1/auth/totp",
        json={"mfa_jeton": mfa_body["mfa_jeton"], "code": current_code(secret)},
    )
    assert totp_resp.status_code == 200, totp_resp.get_json()
    session = totp_resp.get_json()
    assert session["token_type"] == "Bearer"
    assert session["utilisateur"]["totp_actif"] is True
    assert session["access_token"]

    me = client.get("/api/v1/auth/me", headers=auth_header(session["access_token"]))
    assert me.status_code == 200


def test_mfa_replay_same_window_rejected(client, db, admin_user):
    secret = _enable_totp(db, admin_user)
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@test.local", "mot_de_passe": "admin-password-12"},
    )
    jeton = login_resp.get_json()["mfa_jeton"]
    code = current_code(secret)

    first = client.post(
        "/api/v1/auth/totp",
        json={"mfa_jeton": jeton, "code": code},
    )
    assert first.status_code == 200

    # New challenge for second attempt with same code/window
    login_resp2 = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@test.local", "mot_de_passe": "admin-password-12"},
    )
    jeton2 = login_resp2.get_json()["mfa_jeton"]
    replay = client.post(
        "/api/v1/auth/totp",
        json={"mfa_jeton": jeton2, "code": code},
    )
    assert replay.status_code == 401
    assert replay.get_json()["error"]["code"] == "INVALID_TOTP"


def test_mfa_five_failures_invalidate_jeton(client, db, admin_user):
    _enable_totp(db, admin_user)
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@test.local", "mot_de_passe": "admin-password-12"},
    )
    jeton = login_resp.get_json()["mfa_jeton"]

    for _ in range(5):
        fail = client.post(
            "/api/v1/auth/totp",
            json={"mfa_jeton": jeton, "code": "000000"},
        )
        assert fail.status_code == 401

    assert db.mfa_challenges.count_documents({}) == 0
    again = client.post(
        "/api/v1/auth/totp",
        json={"mfa_jeton": jeton, "code": "000000"},
    )
    assert again.status_code == 401
    assert again.get_json()["error"]["code"] == "INVALID_MFA"


def test_mfa_expired_jeton_rejected(client, db, admin_user, monkeypatch):
    secret = _enable_totp(db, admin_user)
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@test.local", "mot_de_passe": "admin-password-12"},
    )
    jeton = login_resp.get_json()["mfa_jeton"]

    future = datetime.now(UTC) + timedelta(minutes=10)

    def fake_now():
        return future

    monkeypatch.setattr("app.routes.auth.utc_now", fake_now)
    expired = client.post(
        "/api/v1/auth/totp",
        json={"mfa_jeton": jeton, "code": current_code(secret)},
    )
    assert expired.status_code == 401
    assert expired.get_json()["error"]["code"] == "INVALID_MFA"


def test_activation_without_enrollment_conflict(client, admin_token):
    response = client.post(
        "/api/v1/moi/totp/activation",
        headers=auth_header(admin_token),
        json={"code": "123456"},
    )
    assert response.status_code == 409


def test_login_without_totp_still_issues_session(client, admin_user):
    token = login(client, "admin@test.local", "admin-password-12")
    assert token
