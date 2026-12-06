#!/bin/bash
# Copy TLS trust + mTLS client material to the frontend VM (never api.key / lab-ca.key).
# Usage (from backend):
#   ./scripts/copy_certs_to_frontend.sh
#   FRONTEND_HOST=kylian@10.11.14.77 FRONTEND_DIR=~/projects/rt0705-videotheque-serveur ./scripts/copy_certs_to_frontend.sh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CERTS="${CERTS_DIR:-$ROOT/certs}"
FRONTEND_HOST="${FRONTEND_HOST:-kylian@10.11.14.77}"
FRONTEND_DIR="${FRONTEND_DIR:-~/projects/rt0705-videotheque-serveur}"
REMOTE_CERTS="${FRONTEND_DIR}/certs"

for f in lab-ca.crt frontend.crt frontend.key; do
  if [[ ! -f "$CERTS/$f" ]]; then
    echo "error: missing $CERTS/$f" >&2
    echo "  run ./scripts/gen_lab_certs.sh and ./scripts/gen_client_cert.sh first" >&2
    exit 1
  fi
done

echo "==> Creating ${REMOTE_CERTS} on ${FRONTEND_HOST}"
ssh "${FRONTEND_HOST}" "mkdir -p ${REMOTE_CERTS}"

echo "==> Copying lab-ca.crt, frontend.crt, frontend.key"
scp \
  "$CERTS/lab-ca.crt" \
  "$CERTS/frontend.crt" \
  "$CERTS/frontend.key" \
  "${FRONTEND_HOST}:${REMOTE_CERTS}/"

echo
echo "Done. On the frontend VM, point the API client to:"
echo "  API_BASE_URL=https://10.11.14.76:5000"
echo "  API_CA_CERT=\${FRONTEND_DIR}/certs/lab-ca.crt   # verify server"
echo "  API_CLIENT_CERT=\${FRONTEND_DIR}/certs/frontend.crt"
echo "  API_CLIENT_KEY=\${FRONTEND_DIR}/certs/frontend.key"
echo
echo "Python requests example:"
echo "  requests.get(url, verify=API_CA_CERT, cert=(API_CLIENT_CERT, API_CLIENT_KEY))"
echo
echo "Quick check from frontend:"
echo "  ssh ${FRONTEND_HOST} 'curl -sS --cacert ${REMOTE_CERTS}/lab-ca.crt --cert ${REMOTE_CERTS}/frontend.crt --key ${REMOTE_CERTS}/frontend.key https://10.11.14.76:5000/health'"
