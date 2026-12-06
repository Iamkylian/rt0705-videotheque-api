"""Gunicorn SSL hooks: optional mTLS + CRL check for revoked client certs.

Python 3.12 has no load_verify_locations(crlfile=...); use an OpenSSL
capath (certs/ca-trust, maintained by scripts/refresh_ca_trust.sh).
"""

from __future__ import annotations

import os
import ssl


def ssl_context(conf, default_ssl_context_factory):
    """Build a server TLS context; optionally require client certs and honor CRL."""
    del default_ssl_context_factory  # explicit context — avoids double-loading CA/CRL

    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(certfile=conf.certfile, keyfile=conf.keyfile)

    if os.environ.get("TLS_MTLS", "0") != "1":
        context.verify_mode = ssl.CERT_NONE
        return context

    cafile = os.environ.get("TLS_CA_FILE", "/certs/lab-ca.crt")
    capath = os.environ.get("TLS_CA_TRUST", "/certs/ca-trust")

    context.verify_mode = ssl.CERT_REQUIRED
    context.check_hostname = False

    if os.path.isdir(capath) and any(
        name.endswith(".r0") or name.endswith(".r1") for name in os.listdir(capath)
    ):
        context.load_verify_locations(capath=capath)
        context.verify_flags = ssl.VERIFY_CRL_CHECK_LEAF
    else:
        context.load_verify_locations(cafile=cafile)

    return context
