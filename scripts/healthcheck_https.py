#!/usr/bin/env python3
"""Container healthcheck: HTTPS /health, with optional client cert (mTLS)."""

from __future__ import annotations

import os
import ssl
import sys
import urllib.error
import urllib.request


def main() -> int:
    ca = os.environ.get("TLS_CA_FILE", "/certs/lab-ca.crt")
    ctx = ssl.create_default_context(cafile=ca)
    if os.environ.get("TLS_MTLS", "0") == "1":
        cert = os.environ.get("TLS_CLIENT_CERT", "/certs/frontend.crt")
        key = os.environ.get("TLS_CLIENT_KEY", "/certs/frontend.key")
        ctx.load_cert_chain(certfile=cert, keyfile=key)
    try:
        urllib.request.urlopen(
            "https://127.0.0.1:5000/health",
            context=ctx,
            timeout=3,
        )
    except (urllib.error.URLError, TimeoutError, ssl.SSLError) as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
