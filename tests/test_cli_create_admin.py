"""P1-3: admin CLI must not accept password on the command line."""

from __future__ import annotations

import mongomock
import pytest

from app import cli_create_admin as cli


def test_parse_args_rejects_password_flag():
    with pytest.raises(SystemExit):
        cli.parse_args(
            [
                "--email",
                "admin@test.local",
                "--nom-affiche",
                "Admin",
                "--password",
                "should-not-work",
            ]
        )


def test_resolve_password_prefers_admin_password_env(monkeypatch):
    monkeypatch.setenv("ADMIN_PASSWORD", "from-env-password-12")

    def fail_getpass(*_args, **_kwargs):
        raise AssertionError("getpass must not be called when ADMIN_PASSWORD is set")

    monkeypatch.setattr(cli.getpass, "getpass", fail_getpass)
    assert cli.resolve_password() == "from-env-password-12"


def test_resolve_password_uses_getpass_when_env_unset(monkeypatch):
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    monkeypatch.setattr(cli.getpass, "getpass", lambda *_a, **_k: "from-getpass-12")
    assert cli.resolve_password() == "from-getpass-12"


def test_main_creates_admin_from_env_password(monkeypatch):
    mock_client = mongomock.MongoClient()
    monkeypatch.setenv("ADMIN_PASSWORD", "admin-password-12")
    monkeypatch.setenv("MONGO_URI", "mongodb://localhost/videotheque")
    monkeypatch.setenv("MONGO_DB_NAME", "videotheque")
    monkeypatch.setattr(cli, "MongoClient", lambda *a, **k: mock_client)
    monkeypatch.setattr(cli, "load_dotenv", lambda: None)

    code = cli.main(["--email", "admin@test.local", "--nom-affiche", "Admin"])
    assert code == 0

    user = mock_client["videotheque"].utilisateurs.find_one(
        {"email": "admin@test.local"}
    )
    assert user is not None
    assert user["role"] == "admin"
    assert "password_hash" in user
    assert user["password_hash"] != "admin-password-12"
