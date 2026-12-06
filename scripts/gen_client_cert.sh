#!/bin/bash
# Issue a client certificate for the frontend (P3-5 mTLS), signed by the lab CA.
# Usage: ./scripts/gen_client_cert.sh [CN]
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CERTS="${CERTS_DIR:-$ROOT/certs}"
CN="${1:-rt0705-frontend}"
DAYS="${DAYS_CLIENT:-825}"

if [[ ! -f "$CERTS/lab-ca.crt" || ! -f "$CERTS/lab-ca.key" ]]; then
  echo "error: lab CA missing — run ./scripts/gen_lab_certs.sh first" >&2
  exit 1
fi

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

openssl genrsa -out "$TMP/frontend.key" 2048
openssl req -new \
  -key "$TMP/frontend.key" \
  -out "$TMP/frontend.csr" \
  -subj "/O=RT0705 Lab/CN=${CN}"

cat > "$TMP/frontend.ext" <<EOF
basicConstraints = CA:FALSE
keyUsage = digitalSignature, keyEncipherment
extendedKeyUsage = clientAuth
EOF

openssl x509 -req \
  -in "$TMP/frontend.csr" \
  -CA "$CERTS/lab-ca.crt" \
  -CAkey "$CERTS/lab-ca.key" \
  -CAcreateserial \
  -out "$TMP/frontend.crt" \
  -days "$DAYS" \
  -sha256 \
  -extfile "$TMP/frontend.ext"

# Keep previous material for revoke/incident checks (gitignored under certs/).
if [[ -f "$CERTS/frontend.crt" ]]; then
  cp -a "$CERTS/frontend.crt" "$CERTS/frontend.crt.prev"
fi
if [[ -f "$CERTS/frontend.key" ]]; then
  cp -a "$CERTS/frontend.key" "$CERTS/frontend.key.prev"
  chmod 600 "$CERTS/frontend.key.prev" 2>/dev/null || true
fi

install -m 644 "$TMP/frontend.crt" "$CERTS/frontend.crt"
install -m 600 "$TMP/frontend.key" "$CERTS/frontend.key"
# Bundle for some HTTP clients (contains the private key → 600).
cat "$CERTS/frontend.crt" "$CERTS/frontend.key" > "$CERTS/frontend.pem"
chmod 600 "$CERTS/frontend.pem"

# Revoke the previous client cert so leaked keys stop working (CRL).
if [[ -f "$CERTS/frontend.crt.prev" ]]; then
  "$(cd "$(dirname "$0")" && pwd)/revoke_client_cert.sh" "$CERTS/frontend.crt.prev" || true
fi

echo "Generated client cert for CN=${CN}:"
echo "  $CERTS/frontend.crt"
echo "  $CERTS/frontend.key"
echo "  $CERTS/frontend.pem"
echo "Copy with ./scripts/copy_certs_to_frontend.sh ; API needs recreate if CRL changed."
echo
echo "Permissions: private key/pem are mode 600."
echo "The API container healthcheck (USER app) must read certs/frontend.key via the bind mount."
echo "Lab choice after generation on the backend host:"
echo "  chmod 644 certs/frontend.key    # simplest for non-root container read"
echo "  # or: chmod 640 + chgrp matching a shared group mapped into the container"
