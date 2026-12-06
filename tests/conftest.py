"""Pytest fixtures: Flask app + mongomock database."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import mongomock
import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault(
    "MONGO_URI",
    "mongodb://videotheque_app:test@localhost:27017/videotheque?authSource=videotheque",
)
os.environ.setdefault("MONGO_DB_NAME", "videotheque")
if not os.environ.get("TOTP_ENC_KEY"):
    from cryptography.fernet import Fernet

    os.environ["TOTP_ENC_KEY"] = Fernet.generate_key().decode()


@pytest.fixture()
def app(monkeypatch):
    mock_client = mongomock.MongoClient()

    import app as app_module

    monkeypatch.setattr(app_module, "MongoClient", lambda *args, **kwargs: mock_client)

    application = app_module.create_app()
    application.config.update(TESTING=True)
    yield application


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def db(app):
    return app.extensions["db"]


def create_user_doc(db, *, email: str, password: str, role: str, nom: str = "User"):
    from app.security import hash_password, utc_now

    now = utc_now()
    doc = {
        "email": email.lower(),
        "nom_affiche": nom,
        "role": role,
        "password_hash": hash_password(password),
        "actif": True,
        "cree_le": now,
        "modifie_le": now,
    }
    result = db.utilisateurs.insert_one(doc)
    doc["_id"] = result.inserted_id
    return doc


@pytest.fixture()
def admin_user(db):
    return create_user_doc(
        db,
        email="admin@test.local",
        password="admin-password-12",
        role="admin",
        nom="Admin",
    )


@pytest.fixture()
def normal_user(db):
    return create_user_doc(
        db,
        email="user@test.local",
        password="user-password-12",
        role="user",
        nom="User",
    )


def login(client, email: str, password: str) -> str:
    response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "mot_de_passe": password},
    )
    assert response.status_code == 200, response.get_json()
    return response.get_json()["access_token"]


@pytest.fixture()
def admin_token(client, admin_user):
    return login(client, "admin@test.local", "admin-password-12")


@pytest.fixture()
def user_token(client, normal_user):
    return login(client, "user@test.local", "user-password-12")


def auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


SAMPLE_FILM = {
    "titre": "Inception",
    "annee": 2010,
    "genres": ["Science-fiction"],
    "supports": [
        {
            "type": "physique",
            "format": "Blu-ray",
            "emplacement": "Etagere A2",
        }
    ],
}
