"""Health endpoint cases (P1-5 version field; T22 MongoDB down)."""

from __future__ import annotations

from pymongo.errors import ConnectionFailure


def test_health_ok_includes_version(client, monkeypatch):
    monkeypatch.setenv("GIT_SHA", "abc123def")
    response = client.get("/health")
    assert response.status_code == 200
    body = response.get_json()
    assert body["status"] == "ok"
    assert body["service"] == "rt0705-videotheque-api"
    assert body["mongodb"] == "up"
    assert body["version"] == "abc123def"


def test_health_version_defaults_to_dev(client, monkeypatch):
    monkeypatch.delenv("GIT_SHA", raising=False)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.get_json()["version"] == "dev"


def test_t22_health_503_when_mongo_ping_fails(client, app, monkeypatch):
    """T22: /health returns 503 when MongoDB ping fails (simulated)."""

    class _FailingAdmin:
        def command(self, *_args, **_kwargs):
            raise ConnectionFailure("simulated mongo down")

    monkeypatch.setattr(app.extensions["mongo_client"], "admin", _FailingAdmin())
    response = client.get("/health")
    assert response.status_code == 503
    body = response.get_json()
    assert body["status"] == "degraded"
    assert body["mongodb"] == "down"
    assert body["service"] == "rt0705-videotheque-api"
    assert "version" in body

