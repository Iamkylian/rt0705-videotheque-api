#!/bin/bash
# Copy TLS trust + mTLS client + nginx server material to the frontend VM
# (never api.key / lab-ca.key).
# Usage (from backend):
#   ./scripts/copy_certs_to_frontend.sh
#   FRONTEND_HOST=kylian@10.11.14.77 FRONTEND_DIR=~/projects/rt0705-videotheque-serveur ./scripts/copy_certs_to_frontend.sh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CERTS="${CERTS_DIR:-$ROOT/certs}"
FRONTEND_HOST="${FRONTEND_HOST:-kylian@10.11.14.77}"
FRONTEND_DIR="${FRONTEND_DIR:-~/projects/rt0705-videotheque-serveur}"
REMOTE_CERTS="${FRONTEND_DIR}/certs"

for f in lab-ca.crt frontend.crt frontend.key web.crt web.key; do
  if [[ ! -f "$CERTS/$f" ]]; then
    echo "error: missing $CERTS/$f" >&2
    echo "  run ./scripts/gen_lab_certs.sh, ./scripts/gen_client_cert.sh, ./scripts/gen_web_cert.sh" >&2
    exit 1
  fi
done

echo "==> Creating ${REMOTE_CERTS} on ${FRONTEND_HOST}"
ssh "${FRONTEND_HOST}" "mkdir -p ${REMOTE_CERTS}"

echo "==> Copying lab-ca.crt, frontend.crt/key (mTLS client), web.crt/key (nginx server)"
scp \
  "$CERTS/lab-ca.crt" \
  "$CERTS/frontend.crt" \
  "$CERTS/frontend.key" \
  "$CERTS/web.crt" \
  "$CERTS/web.key" \
  "${FRONTEND_HOST}:${REMOTE_CERTS}/"

echo "==> Ensuring nginx can read web.key on the frontend host (lab bind-mount)"
ssh "${FRONTEND_HOST}" "chmod 644 ${REMOTE_CERTS}/web.key ${REMOTE_CERTS}/frontend.key 2>/dev/null || true"

echo
echo "Done. On the frontend VM:"
echo "  nginx ssl_certificate     ${REMOTE_CERTS}/web.crt"
echo "  nginx ssl_certificate_key ${REMOTE_CERTS}/web.key"
echo "  API mTLS client:          frontend.crt + frontend.key"
echo "  trust store / curl:       lab-ca.crt"
echo
echo "Quick checks:"
echo "  # API from frontend"
echo "  ssh ${FRONTEND_HOST} 'curl -sS --cacert ${REMOTE_CERTS}/lab-ca.crt --cert ${REMOTE_CERTS}/frontend.crt --key ${REMOTE_CERTS}/frontend.key https://10.11.14.76:5000/health'"
echo "  # nginx HTTPS (no -k)"
echo "  ssh ${FRONTEND_HOST} 'curl -sS --cacert ${REMOTE_CERTS}/lab-ca.crt https://127.0.0.1/health'"
