"""Unit tests for scripts/smoke_api.py (no live network calls)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load_smoke_api():
    path = ROOT / "scripts" / "smoke_api.py"
    spec = importlib.util.spec_from_file_location("smoke_api", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


smoke_api = _load_smoke_api()


def test_default_arguments():
    args = smoke_api.build_parser().parse_args([])
    assert args.base_url == "https://127.0.0.1:5000"
    assert args.cacert == "certs/lab-ca.crt"
    assert args.cert == "certs/frontend.crt"
    assert args.key == "certs/frontend.key"
    assert args.admin_email is None
    assert args.tmdb is False
    assert args.no_color is False


def test_parser_has_no_password_or_insecure_options():
    parser = smoke_api.build_parser()
    actions = []
    for action in parser._actions:
        opts = list(action.option_strings) + [action.dest or ""]
        actions.extend(opts)
    joined = " ".join(actions).lower()
    assert "password" not in joined
    assert "mot_de_passe" not in joined
    assert "insecure" not in joined
    assert "no-verify" not in joined
    assert "no_verify" not in joined
    assert "-k" not in actions


@pytest.mark.parametrize(
    "biz",
    [
        "access_token",
        "mfa_jeton",
        "secret-access_token-value",
        "leak mfa_jeton here",
    ],
)
def test_format_check_line_redacts_sensitive_biz(biz: str):
    line = smoke_api.format_check_line(
        True, "POST", "/api/v1/auth/login", status=200, biz=biz, color=False
    )
    assert "access_token" not in line
    assert "mfa_jeton" not in line
    assert "(redacted)" in line


def test_format_check_line_allows_safe_codes():
    line = smoke_api.format_check_line(
        False,
        "GET",
        "/api/v1/films",
        status=401,
        biz="UNAUTHORIZED",
        color=False,
    )
    assert "[FAIL]" in line
    assert "UNAUTHORIZED" in line
    assert "access_token" not in line
    assert "mfa_jeton" not in line


def test_format_check_line_redacts_sensitive_note():
    line = smoke_api.format_check_line(
        True,
        "GET",
        "/health",
        status=200,
        note="token=access_token_abc",
        color=False,
    )
    assert "access_token_abc" not in line
    assert "redacted" in line
