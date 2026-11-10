"""Uniform API error payloads (OpenAPI Erreur schema)."""

from __future__ import annotations

from flask import jsonify


def error_response(
    status: int,
    code: str,
    message: str,
    details: list | None = None,
):
    body = {
        "error": {
            "code": code,
            "message": message,
            "details": details or [],
        }
    }
    return jsonify(body), status
