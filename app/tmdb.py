"""TMDB API client (called only from this API tier; token never exposed)."""

from __future__ import annotations

import json
import os
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

TMDB_API_BASE = "https://api.themoviedb.org/3"
TMDB_IMAGE_BASE = "https://image.tmdb.org/t/p"
TMDB_TIMEOUT_SECONDS = 5
TMDB_LANGUAGE = "fr-FR"


class TmdbUnavailable(Exception):
    """Network, timeout, auth, or unexpected TMDB failure."""


class TmdbNotFound(Exception):
    """TMDB resource does not exist."""


def _token() -> str:
    return (os.environ.get("TMDB_API_TOKEN") or "").strip()


def _image_url(path: str | None, size: str) -> str | None:
    if not path or not isinstance(path, str):
        return None
    return f"{TMDB_IMAGE_BASE}/{size}{path}"


def _http_get(url: str, token: str) -> dict[str, Any]:
    """GET JSON from TMDB. Overridable in tests (no real network)."""
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.netloc.endswith("themoviedb.org"):
        raise TmdbUnavailable("refusing non-HTTPS TMDB URL")

    request = Request(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        },
        method="GET",
    )
    try:
        # B310: urlopen is safe here — scheme/host validated above (https + themoviedb.org).
        with urlopen(request, timeout=TMDB_TIMEOUT_SECONDS) as response:  # nosec B310
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        if exc.code == 404:
            raise TmdbNotFound from exc
        raise TmdbUnavailable from exc
    except (URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        raise TmdbUnavailable from exc

    if not isinstance(payload, dict):
        raise TmdbUnavailable("unexpected TMDB payload")
    return payload


def _year_from_release_date(value: Any) -> int | None:
    if not isinstance(value, str) or len(value) < 4:
        return None
    year_str = value[:4]
    if not year_str.isdigit():
        return None
    return int(year_str)


def search_movies(query: str, year: int | None = None) -> list[dict[str, Any]]:
    token = _token()
    if not token:
        raise TmdbUnavailable("TMDB_API_TOKEN is not configured")

    params: dict[str, str] = {
        "query": query,
        "language": TMDB_LANGUAGE,
        "include_adult": "false",
    }
    if year is not None:
        params["year"] = str(year)

    url = f"{TMDB_API_BASE}/search/movie?{urlencode(params)}"
    data = _http_get(url, token)
    results = data.get("results") or []
    items: list[dict[str, Any]] = []
    if not isinstance(results, list):
        return items

    for raw in results:
        if not isinstance(raw, dict):
            continue
        tmdb_id = raw.get("id")
        if not isinstance(tmdb_id, int):
            continue
        titre = raw.get("title")
        if not isinstance(titre, str) or not titre.strip():
            continue
        items.append(
            {
                "tmdb_id": tmdb_id,
                "titre": titre.strip(),
                "annee": _year_from_release_date(raw.get("release_date")),
                "affiche": _image_url(raw.get("poster_path"), "w500"),
            }
        )
    return items


def get_movie(tmdb_id: int) -> dict[str, Any]:
    token = _token()
    if not token:
        raise TmdbUnavailable("TMDB_API_TOKEN is not configured")

    params = {
        "language": TMDB_LANGUAGE,
        "append_to_response": "credits,videos",
    }
    url = f"{TMDB_API_BASE}/movie/{tmdb_id}?{urlencode(params)}"
    data = _http_get(url, token)

    titre = data.get("title")
    if not isinstance(titre, str) or not titre.strip():
        raise TmdbUnavailable("movie missing title")

    realisateur = None
    credits = data.get("credits") or {}
    crew = credits.get("crew") if isinstance(credits, dict) else None
    if isinstance(crew, list):
        for member in crew:
            if isinstance(member, dict) and member.get("job") == "Director":
                name = member.get("name")
                if isinstance(name, str) and name.strip():
                    realisateur = name.strip()
                    break

    genres: list[str] = []
    raw_genres = data.get("genres") or []
    if isinstance(raw_genres, list):
        for genre in raw_genres:
            if isinstance(genre, dict) and isinstance(genre.get("name"), str):
                name = genre["name"].strip()
                if name:
                    genres.append(name)

    duree = data.get("runtime")
    if not isinstance(duree, int) or duree < 1:
        duree = None

    synopsis = data.get("overview")
    if not isinstance(synopsis, str) or not synopsis.strip():
        synopsis = None
    else:
        synopsis = synopsis.strip()

    bande_annonce = None
    videos = data.get("videos") or {}
    results = videos.get("results") if isinstance(videos, dict) else None
    if isinstance(results, list):
        for video in results:
            if not isinstance(video, dict):
                continue
            if video.get("site") == "YouTube" and video.get("type") == "Trailer":
                key = video.get("key")
                if isinstance(key, str) and key:
                    bande_annonce = key
                    break

    return {
        "tmdb_id": tmdb_id,
        "titre": titre.strip(),
        "annee": _year_from_release_date(data.get("release_date")),
        "realisateur": realisateur,
        "genres": genres,
        "duree_minutes": duree,
        "synopsis": synopsis,
        "affiche_url": _image_url(data.get("poster_path"), "w500"),
        "backdrop_url": _image_url(data.get("backdrop_path"), "w780"),
        "bande_annonce_youtube": bande_annonce,
    }
