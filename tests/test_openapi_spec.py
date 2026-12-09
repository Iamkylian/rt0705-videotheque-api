"""OpenAPI document serving and contract ↔ Flask route drift checks."""

from __future__ import annotations

import re
from pathlib import Path

from tests.conftest import auth_header

ROOT = Path(__file__).resolve().parents[1]
OPENAPI_FILE = ROOT / "docs" / "openapi.yaml"

_PATH_RE = re.compile(r"^  (/[^:]+):$")
_METHOD_RE = re.compile(r"^    (get|post|put|patch|delete):$")
_TAG_NAME_RE = re.compile(r"^\s*- name:\s*(.+)$")
_OP_KEY_RE = re.compile(r"^      ([A-Za-z][A-Za-z0-9_]*):\s*(.*)$")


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


def _declared_tags(paths_idx: int, lines: list[str]) -> list[str]:
    declared: list[str] = []
    in_tags = False
    for line in lines[:paths_idx]:
        if line == "tags:":
            in_tags = True
            continue
        if not in_tags:
            continue
        tag_match = _TAG_NAME_RE.match(line)
        if tag_match:
            declared.append(tag_match.group(1).strip())
            continue
        # Tag descriptions / blank lines stay indented or empty.
        if not line or line.startswith((" ", "\t")):
            continue
        break
    return declared


def _operations_metadata(text: str) -> tuple[list[str], list[dict[str, object]]]:
    """Parse tag list and per-operation metadata without a YAML dependency."""
    lines = text.splitlines()
    try:
        paths_idx = next(i for i, line in enumerate(lines) if line == "paths:")
    except StopIteration as exc:
        raise AssertionError("OpenAPI file has no paths: section") from exc

    declared_tags = _declared_tags(paths_idx, lines)
    operations: list[dict[str, object]] = []
    current_path: str | None = None
    current: dict[str, object] | None = None
    mode: str | None = None  # tags | description | None
    description_lines: list[str] = []

    def flush() -> None:
        nonlocal current, mode, description_lines
        if current is None:
            return
        if mode == "description":
            current["description"] = "\n".join(description_lines).strip()
        mode = None
        description_lines = []
        operations.append(current)
        current = None

    for line in lines[paths_idx + 1 :]:
        path_match = _PATH_RE.match(line)
        if path_match:
            flush()
            current_path = path_match.group(1)
            continue

        method_match = _METHOD_RE.match(line)
        if method_match and current_path is not None:
            flush()
            current = {
                "path": current_path,
                "method": method_match.group(1).upper(),
                "tags": [],
                "operationId": None,
                "summary": None,
                "description": None,
            }
            mode = None
            continue

        if current is None:
            continue

        if mode == "description":
            if line.startswith("        ") or line == "":
                description_lines.append(line[8:] if line.startswith("        ") else "")
                continue
            current["description"] = "\n".join(description_lines).strip()
            mode = None

        if mode == "tags":
            if line.startswith("      - "):
                current["tags"].append(line[8:].strip())  # type: ignore[union-attr]
                continue
            mode = None

        key_match = _OP_KEY_RE.match(line)
        if not key_match:
            continue
        key, value = key_match.group(1), key_match.group(2)
        if key == "tags":
            mode = "tags"
            continue
        if key == "operationId":
            current["operationId"] = value.strip() or None
            continue
        if key == "summary":
            current["summary"] = value.strip() or None
            continue
        if key == "description":
            if value.strip() in {"|", ">"}:
                mode = "description"
                description_lines = []
            else:
                current["description"] = value.strip() or None
            continue
        # Another operation-level key ends tag collection (already handled above).

    flush()
    return declared_tags, operations


def test_openapi_operations_have_tags_ids_and_role_descriptions():
    text = OPENAPI_FILE.read_text(encoding="utf-8")
    declared_tags, operations = _operations_metadata(text)
    assert operations, "expected at least one OpenAPI operation"
    assert declared_tags, "expected declared tags"

    declared_set = set(declared_tags)
    used_tags: set[str] = set()
    operation_ids: list[str] = []

    for op in operations:
        path = op["path"]
        method = op["method"]
        tags = op["tags"]
        assert isinstance(tags, list)
        assert len(tags) == 1, f"{method} {path}: expected exactly one tag, got {tags!r}"
        tag = tags[0]
        assert tag in declared_set, f"{method} {path}: undeclared tag {tag!r}"
        used_tags.add(tag)

        operation_id = op["operationId"]
        assert operation_id, f"{method} {path}: missing operationId"
        assert isinstance(operation_id, str)
        operation_ids.append(operation_id)

        summary = op["summary"]
        assert summary, f"{method} {path}: missing summary"

        description = op["description"] or ""
        assert description.startswith("Role: "), (
            f"{method} {path}: description must start with 'Role: ', got {description!r}"
        )

    unused = declared_set - used_tags
    assert unused == set(), f"declared tags with no operations: {sorted(unused)}"

    duplicates = sorted({oid for oid in operation_ids if operation_ids.count(oid) > 1})
    assert duplicates == [], f"duplicate operationId values: {duplicates}"
