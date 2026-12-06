"""P4-2: GHCR image tag validation and deploy.sh tag recording rules."""

from __future__ import annotations

import importlib.util
import os
import subprocess
import textwrap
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


def test_record_tags_never_writes_latest(tmp_path: Path):
    deployed = tmp_path / "deployed"
    previous = tmp_path / "previous"
    script = textwrap.dedent(
        f"""
        set -euo pipefail
        DEPLOYED_FILE="{deployed}"
        PREVIOUS_FILE="{previous}"
        source <(sed -n '/^record_tags()/,/^}}/p' "{ROOT}/scripts/deploy.sh")
        if record_tags latest; then
          echo "record_tags accepted latest" >&2
          exit 1
        fi
        record_tags "62e8660e06c052cf3aa9fc1395ddcb06ba9f8db1"
        test "$(cat "$DEPLOYED_FILE")" = "62e8660e06c052cf3aa9fc1395ddcb06ba9f8db1"
        """
    )
    proc = subprocess.run(
        ["bash", "-c", script],
        check=False,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
    assert deployed.read_text().strip() == "62e8660e06c052cf3aa9fc1395ddcb06ba9f8db1"
    assert not previous.exists() or previous.read_text().strip() != "latest"


def test_record_tags_moves_previous_sha(tmp_path: Path):
    deployed = tmp_path / "deployed"
    previous = tmp_path / "previous"
    old = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    new = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
    deployed.write_text(old + "\n")
    script = textwrap.dedent(
        f"""
        set -euo pipefail
        DEPLOYED_FILE="{deployed}"
        PREVIOUS_FILE="{previous}"
        source <(sed -n '/^record_tags()/,/^}}/p' "{ROOT}/scripts/deploy.sh")
        record_tags "{new}"
        """
    )
    subprocess.run(["bash", "-c", script], check=True, capture_output=True, text=True)
    assert deployed.read_text().strip() == new
    assert previous.read_text().strip() == old


@pytest.mark.parametrize(
    ("previous_value", "deployed_value", "needle"),
    [
        ("latest", "62e8660e06c052cf3aa9fc1395ddcb06ba9f8db1", "latest"),
        ("", "62e8660e06c052cf3aa9fc1395ddcb06ba9f8db1", "empty"),
        (
            "62e8660e06c052cf3aa9fc1395ddcb06ba9f8db1",
            "62e8660e06c052cf3aa9fc1395ddcb06ba9f8db1",
            "equals",
        ),
    ],
)
def test_rollback_rejects_unsafe_previous(
    tmp_path: Path, previous_value: str, deployed_value: str, needle: str
):
    """Exercise --rollback guards without pulling images (fail before docker)."""
    deployed = tmp_path / ".deployed_tag"
    previous = tmp_path / ".previous_tag"
    if previous_value == "":
        previous.write_text("\n")
    else:
        previous.write_text(previous_value + "\n")
    deployed.write_text(deployed_value + "\n")

    env = os.environ.copy()
    env["DEPLOYED_FILE"] = str(deployed)
    env["PREVIOUS_FILE"] = str(previous)

    proc = subprocess.run(
        ["bash", str(ROOT / "scripts" / "deploy.sh"), "--rollback"],
        check=False,
        cwd=ROOT,
        capture_output=True,
        text=True,
        env=env,
    )
    assert proc.returncode != 0
    combined = (proc.stderr + proc.stdout).lower()
    assert "rollback" in combined or "cannot" in combined or "error" in combined
    assert needle in combined
