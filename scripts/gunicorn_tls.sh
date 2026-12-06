#!/bin/sh
# Gunicorn launcher with optional mTLS (P3-3 / P3-5) + CRL when present.
# TLS_MTLS=1 → require a client certificate signed by TLS_CA_FILE.
set -eu

CERTFILE="${TLS_CERTFILE:-/certs/api.crt}"
KEYFILE="${TLS_KEYFILE:-/certs/api.key}"
CAFILE="${TLS_CA_FILE:-/certs/lab-ca.crt}"
CRLFILE="${TLS_CA_CRL:-/certs/lab-ca.crl}"
TRUSTDIR="${TLS_CA_TRUST:-/certs/ca-trust}"

export TLS_CERTFILE="$CERTFILE"
export TLS_KEYFILE="$KEYFILE"
export TLS_CA_FILE="$CAFILE"
export TLS_CA_CRL="$CRLFILE"
export TLS_CA_TRUST="$TRUSTDIR"

set -- \
  gunicorn \
  --bind "0.0.0.0:5000" \
  --workers "2" \
  --threads "2" \
  --certfile "${CERTFILE}" \
  --keyfile "${KEYFILE}" \
  --config "python:app.gunicorn_tls_conf"

if [ "${TLS_MTLS:-0}" = "1" ]; then
  echo "gunicorn_tls: mTLS enabled (client cert required)" >&2
  if [ -d "${TRUSTDIR}" ]; then
    echo "gunicorn_tls: CA trust/CRL capath (${TRUSTDIR})" >&2
  fi
  set -- "$@" --cert-reqs 2 --ca-certs "${CAFILE}"
else
  echo "gunicorn_tls: mTLS disabled (server TLS only)" >&2
fi

set -- "$@" app.wsgi:app
exec "$@"
