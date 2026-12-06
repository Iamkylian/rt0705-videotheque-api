"""P3-2: CLI break-glass TOTP reset."""

from __future__ import annotations

import mongomock

from app import cli_reset_totp as cli
from app.totp_service import encrypt_secret, generate_secret


def test_main_resets_totp_fields(monkeypatch):
    mock_client = mongomock.MongoClient()
    db = mock_client["videotheque"]
    db.utilisateurs.insert_one(
        {
            "email": "admin@test.local",
            "role": "admin",
            "totp_actif": True,
            "totp_secret_enc": encrypt_secret(generate_secret()),
            "totp_last_window": 42,
            "totp_pending_secret_enc": encrypt_secret(generate_secret()),
        }
    )
    user_id = db.utilisateurs.find_one({"email": "admin@test.local"})["_id"]
    db.mfa_challenges.insert_one(
        {"utilisateur_id": user_id, "jeton_hash": "abc", "echecs": 1}
    )

    monkeypatch.setenv("MONGO_URI", "mongodb://localhost/videotheque")
    monkeypatch.setenv("MONGO_DB_NAME", "videotheque")
    monkeypatch.setattr(cli, "MongoClient", lambda *a, **k: mock_client)
    monkeypatch.setattr(cli, "load_dotenv", lambda: None)

    code = cli.main(["--email", "admin@test.local"])
    assert code == 0

    user = db.utilisateurs.find_one({"email": "admin@test.local"})
    assert user["totp_actif"] is False
    assert "totp_secret_enc" not in user
    assert "totp_pending_secret_enc" not in user
    assert "totp_last_window" not in user
    assert db.mfa_challenges.count_documents({"utilisateur_id": user_id}) == 0


def test_main_unknown_email(monkeypatch):
    mock_client = mongomock.MongoClient()
    monkeypatch.setenv("MONGO_URI", "mongodb://localhost/videotheque")
    monkeypatch.setenv("MONGO_DB_NAME", "videotheque")
    monkeypatch.setattr(cli, "MongoClient", lambda *a, **k: mock_client)
    monkeypatch.setattr(cli, "load_dotenv", lambda: None)

    assert cli.main(["--email", "missing@test.local"]) == 1
