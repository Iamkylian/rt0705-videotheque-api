"""Serve the OpenAPI specification (admin only) for frontend Swagger UI."""

from __future__ import annotations

from pathlib import Path

from flask import Blueprint, Response, current_app

from app.auth import require_role
from app.errors import error_response

bp = Blueprint("docs", __name__, url_prefix="/api/v1")


def default_openapi_path() -> Path:
    """Repo-root docs/openapi.yaml relative to this package file."""
    return Path(__file__).resolve().parents[2] / "docs" / "openapi.yaml"


@bp.get("/openapi.yaml")
@require_role("admin")
def openapi_yaml():
    path = Path(current_app.config.get("OPENAPI_PATH", default_openapi_path()))
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return error_response(
            503,
            "SPEC_UNAVAILABLE",
            "Spécification OpenAPI indisponible",
        )
    response = Response(text, mimetype="application/yaml")
    response.headers["Cache-Control"] = "no-store"
    return response
