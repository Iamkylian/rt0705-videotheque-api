"""P4-2: GHCR image tag validation for deploy.sh."""

from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load_image_tag():
    path = ROOT / "scripts" / "image_tag.py"
    spec = importlib.util.spec_from_file_location("image_tag", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


image_tag = _load_image_tag()
is_valid_image_tag = image_tag.is_valid_image_tag


@pytest.mark.parametrize(
    ("tag", "ok"),
    [
        ("latest", True),
        ("abc1234", True),
        ("ABCDEF0", True),
        ("a" * 40, True),
        ("deadbeefcafebabe", True),
        ("", False),
        ("latest!", False),
        ("abc123", False),  # only 6 hex chars
        ("g" * 7, False),
        ("not-a-sha", False),
        ("LATEST", False),
    ],
)
def test_is_valid_image_tag(tag: str, ok: bool):
    assert is_valid_image_tag(tag) is ok


def test_deploy_script_syntax():
    script = ROOT / "scripts" / "deploy.sh"
    subprocess.run(["bash", "-n", str(script)], check=True)


def test_deploy_script_rejects_invalid_tag():
    script = ROOT / "scripts" / "deploy.sh"
    proc = subprocess.run(
        ["bash", str(script), "bad-tag!"],
        check=False,
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert proc.returncode != 0
    combined = (proc.stderr + proc.stdout).lower()
    assert "invalid" in combined
