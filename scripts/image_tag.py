"""Validate GHCR image tags used by scripts/deploy.sh."""

from __future__ import annotations

import re
import sys

# latest, or a Git SHA (short 7 … full 40 hex chars).
_IMAGE_TAG_RE = re.compile(r"^(?:latest|[0-9a-fA-F]{7,40})$")


def is_valid_image_tag(tag: str) -> bool:
    """Return True if tag is 'latest' or a 7–40 char hexadecimal Git SHA."""
    if not isinstance(tag, str) or not tag:
        return False
    return _IMAGE_TAG_RE.fullmatch(tag) is not None


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1:
        print("usage: image_tag.py <tag>", file=sys.stderr)
        return 2
    return 0 if is_valid_image_tag(args[0]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
