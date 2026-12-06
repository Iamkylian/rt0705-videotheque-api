#!/bin/bash
# Append a client certificate to the lab CA CRL (does not rotate the CA).
# Usage: ./scripts/revoke_client_cert.sh path/to/old-frontend.crt
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CERTS="${CERTS_DIR:-$ROOT/certs}"
TARGET="${1:-}"

if [[ -z "$TARGET" || ! -f "$TARGET" ]]; then
  echo "usage: $0 path/to/client.crt" >&2
  exit 2
fi
if [[ ! -f "$CERTS/lab-ca.crt" || ! -f "$CERTS/lab-ca.key" ]]; then
  echo "error: lab CA missing" >&2
  exit 1
fi

python3 - "$CERTS" "$TARGET" <<'PY'
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization

certs = Path(sys.argv[1])
target = Path(sys.argv[2])
ca_key = serialization.load_pem_private_key((certs / "lab-ca.key").read_bytes(), password=None)
ca_cert = x509.load_pem_x509_certificate((certs / "lab-ca.crt").read_bytes())
to_revoke = x509.load_pem_x509_certificate(target.read_bytes())

now = datetime.now(timezone.utc)
existing: list[x509.RevokedCertificate] = []
crl_path = certs / "lab-ca.crl"
if crl_path.is_file():
    old = x509.load_pem_x509_crl(crl_path.read_bytes())
    existing = list(old)

serials = {r.serial_number for r in existing}
if to_revoke.serial_number not in serials:
    existing.append(
        x509.RevokedCertificateBuilder()
        .serial_number(to_revoke.serial_number)
        .revocation_date(now)
        .build()
    )

builder = (
    x509.CertificateRevocationListBuilder()
    .issuer_name(ca_cert.subject)
    .last_update(now)
    .next_update(now + timedelta(days=825))
)
for rev in existing:
    builder = builder.add_revoked_certificate(rev)
crl = builder.sign(private_key=ca_key, algorithm=hashes.SHA256())
crl_path.write_bytes(crl.public_bytes(serialization.Encoding.PEM))
print(f"revoked serial={to_revoke.serial_number:X} -> {crl_path}")
PY

"$(cd "$(dirname "$0")" && pwd)/refresh_ca_trust.sh"
