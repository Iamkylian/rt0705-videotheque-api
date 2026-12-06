#!/bin/bash
# Generate a lab CA and an API server certificate signed by it (P3-3 / D24).
# Output lands in ./certs/ (gitignored). Never commit private keys.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CERTS="${CERTS_DIR:-$ROOT/certs}"
DAYS_CA="${DAYS_CA:-3650}"
DAYS_API="${DAYS_API:-825}"
API_CN="${API_CN:-rt0705-api}"
API_IP="${API_IP:-10.11.14.76}"

mkdir -p "$CERTS"
umask 077

if [[ -f "$CERTS/lab-ca.crt" && -f "$CERTS/api.crt" && -f "$CERTS/api.key" && "${FORCE:-}" != "1" ]]; then
  echo "certs already present in $CERTS (set FORCE=1 to regenerate)" >&2
  exit 0
fi

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

openssl genrsa -out "$TMP/lab-ca.key" 4096
openssl req -x509 -new -nodes \
  -key "$TMP/lab-ca.key" \
  -sha256 \
  -days "$DAYS_CA" \
  -out "$TMP/lab-ca.crt" \
  -subj "/O=RT0705 Lab/CN=RT0705 Lab CA"

openssl genrsa -out "$TMP/api.key" 2048
openssl req -new \
  -key "$TMP/api.key" \
  -out "$TMP/api.csr" \
  -subj "/O=RT0705 Lab/CN=${API_CN}"

cat > "$TMP/api.ext" <<EOF
basicConstraints = CA:FALSE
keyUsage = digitalSignature, keyEncipherment
extendedKeyUsage = serverAuth
subjectAltName = @alt_names

[alt_names]
DNS.1 = localhost
DNS.2 = ${API_CN}
DNS.3 = rt0705-backend
IP.1 = 127.0.0.1
IP.2 = ${API_IP}
EOF

openssl x509 -req \
  -in "$TMP/api.csr" \
  -CA "$TMP/lab-ca.crt" \
  -CAkey "$TMP/lab-ca.key" \
  -CAcreateserial \
  -out "$TMP/api.crt" \
  -days "$DAYS_API" \
  -sha256 \
  -extfile "$TMP/api.ext"

install -m 644 "$TMP/lab-ca.crt" "$CERTS/lab-ca.crt"
install -m 644 "$TMP/api.crt" "$CERTS/api.crt"
# 644: Gunicorn runs as non-root `app` and must read the key via the bind mount.
install -m 644 "$TMP/api.key" "$CERTS/api.key"
# CA private key kept only for optional client certs (P3-5); still local/gitignored.
install -m 600 "$TMP/lab-ca.key" "$CERTS/lab-ca.key"

echo "Generated:"
echo "  $CERTS/lab-ca.crt   (trust on frontend / curl --cacert)"
echo "  $CERTS/api.crt      (Gunicorn --certfile)"
echo "  $CERTS/api.key      (Gunicorn --keyfile)"
echo "  $CERTS/lab-ca.key   (sign client certs later; keep offline)"
