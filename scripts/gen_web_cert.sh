#!/bin/bash
# Issue a *server* certificate for frontend nginx (browser TLS), signed by the lab CA.
# EKU=serverAuth + SAN IP — not to be confused with frontend.crt (mTLS clientAuth).
#
# Usage: ./scripts/gen_web_cert.sh
# Output: certs/web.crt, certs/web.key (gitignored)
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CERTS="${CERTS_DIR:-$ROOT/certs}"
CN="${WEB_CN:-rt0705-web}"
WEB_IP="${WEB_IP:-10.11.14.77}"
DAYS="${DAYS_WEB:-825}"

if [[ ! -f "$CERTS/lab-ca.crt" || ! -f "$CERTS/lab-ca.key" ]]; then
  echo "error: lab CA missing — run ./scripts/gen_lab_certs.sh first" >&2
  exit 1
fi

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

openssl genrsa -out "$TMP/web.key" 2048
openssl req -new \
  -key "$TMP/web.key" \
  -out "$TMP/web.csr" \
  -subj "/O=RT0705 Lab/CN=${CN}"

cat > "$TMP/web.ext" <<EOF
basicConstraints = CA:FALSE
keyUsage = digitalSignature, keyEncipherment
extendedKeyUsage = serverAuth
subjectAltName = @alt_names

[alt_names]
DNS.1 = localhost
DNS.2 = ${CN}
DNS.3 = rt0705-frontend
IP.1 = 127.0.0.1
IP.2 = ${WEB_IP}
EOF

openssl x509 -req \
  -in "$TMP/web.csr" \
  -CA "$CERTS/lab-ca.crt" \
  -CAkey "$CERTS/lab-ca.key" \
  -CAcreateserial \
  -out "$TMP/web.crt" \
  -days "$DAYS" \
  -sha256 \
  -extfile "$TMP/web.ext"

install -m 644 "$TMP/web.crt" "$CERTS/web.crt"
# Private key: 600 on disk. Nginx in Docker must still be able to read the bind mount —
# after copy to the frontend VM, either chmod 644 web.key or chown to the nginx UID.
install -m 600 "$TMP/web.key" "$CERTS/web.key"

echo "Generated nginx server cert for CN=${CN} SAN=IP:${WEB_IP}:"
echo "  $CERTS/web.crt"
echo "  $CERTS/web.key"
echo "Copy with ./scripts/copy_certs_to_frontend.sh and point nginx ssl_certificate / ssl_certificate_key at web.* (not frontend.*)."
echo "Note: mode 600 — if the nginx container cannot read web.key, on the frontend host run:"
echo "  chmod 644 certs/web.key   # lab bind-mount readability"
echo "  # or: chown to the container user/group that runs nginx"
