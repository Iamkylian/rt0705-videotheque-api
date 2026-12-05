"""P2-1 TMDB admin routes — all TMDB HTTP calls are mocked."""

from __future__ import annotations

from io import BytesIO
from urllib.error import HTTPError

import pytest

from app import tmdb as tmdb_module
from tests.conftest import SAMPLE_FILM, auth_header

SEARCH_PAYLOAD = {
    "results": [
        {
            "id": 27205,
            "title": "Inception",
            "release_date": "2010-07-16",
            "poster_path": "/inception.jpg",
        }
    ]
}

MOVIE_PAYLOAD = {
    "id": 27205,
    "title": "Inception",
    "release_date": "2010-07-16",
    "runtime": 148,
    "overview": "Un rêve dans un rêve.",
    "poster_path": "/inception.jpg",
    "backdrop_path": "/inception-bg.jpg",
    "genres": [{"name": "Science-fiction"}, {"name": "Thriller"}],
    "credits": {
        "crew": [
            {"job": "Producer", "name": "Emma Thomas"},
            {"job": "Director", "name": "Christopher Nolan"},
        ]
    },
    "videos": {
        "results": [
            {"site": "Vimeo", "type": "Trailer", "key": "notyoutube"},
            {"site": "YouTube", "type": "Teaser", "key": "teaserkey01"},
            {"site": "YouTube", "type": "Trailer", "key": "dQw4w9WgXcQ"},
        ]
    },
}


def _mock_http_get_factory(payload_by_substring: dict[str, dict]):
    def _mock(url: str, token: str) -> dict:
        assert token == "test-tmdb-token"
        for needle, payload in payload_by_substring.items():
            if needle in url:
                return payload
        raise AssertionError(f"unexpected TMDB url: {url}")

    return _mock


def test_tmdb_recherche_ok(client, admin_token, monkeypatch):
    monkeypatch.setenv("TMDB_API_TOKEN", "test-tmdb-token")
    monkeypatch.setattr(
        tmdb_module,
        "_http_get",
        _mock_http_get_factory({"/search/movie": SEARCH_PAYLOAD}),
    )

    response = client.get(
        "/api/v1/tmdb/recherche?q=Inception&annee=2010",
        headers=auth_header(admin_token),
    )
    assert response.status_code == 200
    body = response.get_json()
    assert body["items"] == [
        {
            "tmdb_id": 27205,
            "titre": "Inception",
            "annee": 2010,
            "affiche": "https://image.tmdb.org/t/p/w500/inception.jpg",
        }
    ]


def test_tmdb_film_detail_ok(client, admin_token, monkeypatch):
    monkeypatch.setenv("TMDB_API_TOKEN", "test-tmdb-token")
    monkeypatch.setattr(
        tmdb_module,
        "_http_get",
        _mock_http_get_factory({"/movie/27205": MOVIE_PAYLOAD}),
    )

    response = client.get(
        "/api/v1/tmdb/films/27205",
        headers=auth_header(admin_token),
    )
    assert response.status_code == 200
    body = response.get_json()
    assert body["tmdb_id"] == 27205
    assert body["titre"] == "Inception"
    assert body["realisateur"] == "Christopher Nolan"
    assert body["genres"] == ["Science-fiction", "Thriller"]
    assert body["duree_minutes"] == 148
    assert body["bande_annonce_youtube"] == "dQw4w9WgXcQ"
    assert body["affiche_url"].startswith("https://image.tmdb.org/")
    assert body["backdrop_url"].startswith("https://image.tmdb.org/")


def test_tmdb_recherche_forbidden_for_user(client, user_token, monkeypatch):
    monkeypatch.setenv("TMDB_API_TOKEN", "test-tmdb-token")
    response = client.get(
        "/api/v1/tmdb/recherche?q=Matrix",
        headers=auth_header(user_token),
    )
    assert response.status_code == 403


def test_tmdb_recherche_unauthorized(client):
    response = client.get("/api/v1/tmdb/recherche?q=Matrix")
    assert response.status_code == 401


def test_tmdb_recherche_missing_q(client, admin_token):
    response = client.get(
        "/api/v1/tmdb/recherche",
        headers=auth_header(admin_token),
    )
    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "BAD_REQUEST"


def test_tmdb_unavailable_on_network_error(client, admin_token, monkeypatch):
    monkeypatch.setenv("TMDB_API_TOKEN", "test-tmdb-token")

    def boom(_url: str, _token: str):
        raise tmdb_module.TmdbUnavailable("timeout")

    monkeypatch.setattr(tmdb_module, "_http_get", boom)
    response = client.get(
        "/api/v1/tmdb/recherche?q=Inception",
        headers=auth_header(admin_token),
    )
    assert response.status_code == 503
    assert response.get_json()["error"]["code"] == "TMDB_UNAVAILABLE"


def test_tmdb_film_not_found(client, admin_token, monkeypatch):
    monkeypatch.setenv("TMDB_API_TOKEN", "test-tmdb-token")

    def not_found(_url: str, _token: str):
        raise tmdb_module.TmdbNotFound()

    monkeypatch.setattr(tmdb_module, "_http_get", not_found)
    response = client.get(
        "/api/v1/tmdb/films/999999",
        headers=auth_header(admin_token),
    )
    assert response.status_code == 404


def test_film_create_with_tmdb_fields(client, admin_token):
    payload = {
        **SAMPLE_FILM,
        "tmdb_id": 27205,
        "backdrop_url": "https://image.tmdb.org/t/p/w780/bg.jpg",
        "bande_annonce_youtube": "dQw4w9WgXcQ",
    }
    response = client.post(
        "/api/v1/films",
        headers=auth_header(admin_token),
        json=payload,
    )
    assert response.status_code == 201
    body = response.get_json()
    assert body["tmdb_id"] == 27205
    assert body["backdrop_url"] == payload["backdrop_url"]
    assert body["bande_annonce_youtube"] == "dQw4w9WgXcQ"


def test_film_create_rejects_invalid_youtube_key(client, admin_token):
    payload = {
        **SAMPLE_FILM,
        "bande_annonce_youtube": "too-short",
    }
    response = client.post(
        "/api/v1/films",
        headers=auth_header(admin_token),
        json=payload,
    )
    assert response.status_code == 422
    assert response.get_json()["error"]["code"] == "VALIDATION_ERROR"


def test_http_get_maps_404_to_tmdb_not_found(monkeypatch):
    def fake_urlopen(*_args, **_kwargs):
        raise HTTPError(
            "https://api.themoviedb.org/3/movie/1",
            404,
            "Not Found",
            hdrs=None,
            fp=BytesIO(b"{}"),
        )

    monkeypatch.setattr(tmdb_module, "urlopen", fake_urlopen)
    with pytest.raises(tmdb_module.TmdbNotFound):
        tmdb_module._http_get("https://api.themoviedb.org/3/movie/1", "token")
