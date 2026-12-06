#!/bin/bash
# Coordinated start of backend then frontend Compose stacks.
# Run from the student PC (or any host with SSH aliases rt0705-backend / rt0705-frontend).
set -euo pipefail

BACKEND_HOST="${BACKEND_HOST:-rt0705-backend}"
FRONTEND_HOST="${FRONTEND_HOST:-rt0705-frontend}"
BACKEND_DIR="${BACKEND_DIR:-~/projects/rt0705-videotheque-api}"
FRONTEND_DIR="${FRONTEND_DIR:-~/projects/rt0705-videotheque-serveur}"
# CA path on the backend host (used by curl --cacert over SSH).
BACKEND_CA="${BACKEND_CA:-${BACKEND_DIR}/certs/lab-ca.crt}"
BACKEND_CERT="${BACKEND_CERT:-${BACKEND_DIR}/certs/frontend.crt}"
BACKEND_KEY="${BACKEND_KEY:-${BACKEND_DIR}/certs/frontend.key}"
DEPLOY_TAG="${DEPLOY_TAG:-latest}"

echo "==> Deploying backend API from GHCR on ${BACKEND_HOST} (tag=${DEPLOY_TAG})"
ssh -t "${BACKEND_HOST}" "cd ${BACKEND_DIR} && sudo ./scripts/deploy.sh ${DEPLOY_TAG}"

echo "==> Waiting for API /health (HTTPS + mTLS)"
for i in $(seq 1 30); do
  if ssh "${BACKEND_HOST}" "curl -sf --cacert ${BACKEND_CA} --cert ${BACKEND_CERT} --key ${BACKEND_KEY} https://127.0.0.1:5000/health >/dev/null"; then
    echo "API is up"
    break
  fi
  if [ "$i" -eq 30 ]; then
    echo "API health check failed" >&2
    exit 1
  fi
  sleep 2
done

echo "==> Starting frontend on ${FRONTEND_HOST}"
ssh -t "${FRONTEND_HOST}" "cd ${FRONTEND_DIR} && sudo docker compose up -d --build"

echo "==> Waiting for web /health"
for i in $(seq 1 30); do
  if ssh "${FRONTEND_HOST}" "curl -sf http://127.0.0.1:8080/health >/dev/null"; then
    echo "Frontend is up"
    break
  fi
  if [ "$i" -eq 30 ]; then
    echo "Frontend health check failed" >&2
    exit 1
  fi
  sleep 2
done

echo "Stack ready:"
echo "  API  https://10.11.14.76:5000/health  (curl --cacert + client cert)"
echo "  WEB  http://10.11.14.77:8080/"
