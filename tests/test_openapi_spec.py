"""OpenAPI document serving and contract ↔ Flask route drift checks."""

from __future__ import annotations

import re
from pathlib import Path

from tests.conftest import auth_header

ROOT = Path(__file__).resolve().parents[1]
OPENAPI_FILE = ROOT / "docs" / "openapi.yaml"

_PATH_RE = re.compile(r"^  (/[^:]+):$")
_METHOD_RE = re.compile(r"^    (get|post|put|patch|delete):$")


def _pairs_from_openapi(text: str) -> set[tuple[str, str]]:
    pairs: set[tuple[str, str]] = set()
    current: str | None = None
    for line in text.splitlines():
        path_match = _PATH_RE.match(line)
        if path_match:
            current = path_match.group(1)
            continue
        method_match = _METHOD_RE.match(line)
        if method_match and current is not None:
            pairs.add((current, method_match.group(1).upper()))
    return pairs


def _flask_rule_to_openapi(rule: str) -> str:
    path = re.sub(r"<int:([^>]+)>", r"{\1}", rule)
    path = re.sub(r"<([^:>]+)>", r"{\1}", path)
    return path


def _pairs_from_flask(app) -> set[tuple[str, str]]:
    pairs: set[tuple[str, str]] = set()
    for rule in app.url_map.iter_rules():
        path = rule.rule
        if not (path.startswith("/api/v1") or path == "/health"):
            continue
        openapi_path = _flask_rule_to_openapi(path)
        for method in rule.methods or ():
            if method in {"HEAD", "OPTIONS"}:
                continue
            pairs.add((openapi_path, method.upper()))
    return pairs


def test_openapi_yaml_admin_ok(client, admin_token):
    response = client.get(
        "/api/v1/openapi.yaml",
        headers=auth_header(admin_token),
    )
    assert response.status_code == 200
    assert response.mimetype == "application/yaml"
    assert "openapi: 3.1.0" in response.get_data(as_text=True)
    assert response.headers.get("Cache-Control") == "no-store"


def test_openapi_yaml_user_forbidden(client, user_token):
    response = client.get(
        "/api/v1/openapi.yaml",
        headers=auth_header(user_token),
    )
    assert response.status_code == 403
    assert response.get_json()["error"]["code"] == "FORBIDDEN"


def test_openapi_yaml_anonymous_unauthorized(client):
    response = client.get("/api/v1/openapi.yaml")
    assert response.status_code == 401
    assert response.get_json()["error"]["code"] == "UNAUTHORIZED"


def test_openapi_yaml_missing_file_returns_503(client, admin_token, app):
    app.config["OPENAPI_PATH"] = "/tmp/rt0705-openapi-does-not-exist.yaml"
    response = client.get(
        "/api/v1/openapi.yaml",
        headers=auth_header(admin_token),
    )
    assert response.status_code == 503
    assert response.get_json()["error"]["code"] == "SPEC_UNAVAILABLE"


def test_contract_matches_flask_routes(app):
    spec_pairs = _pairs_from_openapi(OPENAPI_FILE.read_text(encoding="utf-8"))
    code_pairs = _pairs_from_flask(app)
    only_code = sorted(code_pairs - spec_pairs)
    only_spec = sorted(spec_pairs - code_pairs)
    assert only_code == [], f"routes in code missing from OpenAPI: {only_code}"
    assert only_spec == [], f"routes in OpenAPI missing from code: {only_spec}"
