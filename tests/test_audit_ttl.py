"""P4-1: audit journal retention is 180 days (CNIL n° 2021-122)."""

from __future__ import annotations

from app.audit import AUDIT_TTL_SECONDS


def test_audit_ttl_is_180_days():
    assert AUDIT_TTL_SECONDS == 180 * 24 * 60 * 60
