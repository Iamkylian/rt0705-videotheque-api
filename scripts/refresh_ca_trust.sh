#!/bin/bash
# Build OpenSSL capath (CA + CRL) for Python 3.12 mTLS revocation checks.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CERTS="${CERTS_DIR:-$ROOT/certs}"
TRUST="${CERTS}/ca-trust"

if [[ ! -f "$CERTS/lab-ca.crt" ]]; then
  echo "error: missing $CERTS/lab-ca.crt" >&2
  exit 1
fi

mkdir -p "$TRUST"
# Drop previous hash symlinks; keep directory.
find "$TRUST" -mindepth 1 -maxdepth 1 -exec rm -f {} +
cp -f "$CERTS/lab-ca.crt" "$TRUST/lab-ca.crt"
if [[ -f "$CERTS/lab-ca.crl" ]]; then
  cp -f "$CERTS/lab-ca.crl" "$TRUST/lab-ca.crl"
fi
openssl rehash "$TRUST"
echo "refreshed $TRUST"
ls -la "$TRUST"
