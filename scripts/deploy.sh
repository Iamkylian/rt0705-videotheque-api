#!/bin/bash
# Deploy the API image from GHCR (pull → up → healthy → version check).
# Does NOT run docker login and never handles tokens (D42).
#
# Usage (on rt0705-backend, typically with sudo for Docker):
#   ./scripts/deploy.sh                 # IMAGE_TAG=latest
#   ./scripts/deploy.sh <sha|latest>
#   ./scripts/deploy.sh --rollback      # redeploy .previous_tag (immutable SHA only)
#
# .deployed_tag / .previous_tag always store the full GIT_SHA from /health — never "latest".
# (Frontend equivalent: short version in /health → resolve full SHA via
#  docker inspect … | grep ^GIT_SHA=)
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

DEPLOYED_FILE="${DEPLOYED_FILE:-$ROOT/.deployed_tag}"
PREVIOUS_FILE="${PREVIOUS_FILE:-$ROOT/.previous_tag}"
HEALTH_TIMEOUT="${HEALTH_TIMEOUT:-60}"
COMPOSE=(docker compose -f docker-compose.yml)

usage() {
  echo "usage: $0 [--rollback | <tag>]" >&2
  echo "  tag: latest | Git SHA (7–40 hex chars)" >&2
  exit 2
}

validate_tag() {
  local tag="$1"
  python3 "$ROOT/scripts/image_tag.py" "$tag"
}

fetch_health_version() {
  local ca="${TLS_CA_FILE:-$ROOT/certs/lab-ca.crt}"
  local cert="${TLS_CLIENT_CERT:-$ROOT/certs/frontend.crt}"
  local key="${TLS_CLIENT_KEY:-$ROOT/certs/frontend.key}"
  local url="https://127.0.0.1:5000/health"
  if [[ "${TLS_MTLS:-0}" == "1" || -f "$cert" ]]; then
    curl -sfS --cacert "$ca" --cert "$cert" --key "$key" "$url"
  else
    curl -sfS --cacert "$ca" "$url"
  fi
}

wait_healthy() {
  local i status
  for i in $(seq 1 "$HEALTH_TIMEOUT"); do
    status="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' rt0705-api 2>/dev/null || true)"
    if [[ "$status" == "healthy" ]]; then
      echo "api is healthy"
      return 0
    fi
    sleep 1
  done
  echo "error: api not healthy within ${HEALTH_TIMEOUT}s (last status=${status:-unknown})" >&2
  "${COMPOSE[@]}" logs api --tail 40 >&2 || true
  return 1
}

# Print full SHA from /health to stdout; verify it matches requested pull tag when not latest.
resolved_sha_from_health() {
  local tag="$1"
  local body version
  body="$(fetch_health_version)" || {
    echo "error: /health request failed" >&2
    return 1
  }
  version="$(python3 -c "import json,sys; print(json.load(sys.stdin).get('version',''))" <<<"$body")"
  if [[ -z "$version" ]]; then
    echo "error: /health missing version field: $body" >&2
    return 1
  fi
  if [[ "$version" == "latest" ]]; then
    echo "error: /health version must be a Git SHA, got 'latest'" >&2
    return 1
  fi
  if [[ "$tag" == "latest" ]]; then
    echo "deployed version=$version (pulled tag=latest)" >&2
  elif [[ "$version" == "$tag" || "$version" == "${tag:0:7}" || "$tag" == "${version:0:7}" ]]; then
    echo "deployed version=$version matches tag=$tag" >&2
  else
    echo "error: /health version='$version' does not match requested tag='$tag'" >&2
    return 1
  fi
  printf '%s\n' "$version"
}

# Persist immutable SHAs only — never the floating label "latest".
record_tags() {
  local resolved_sha="$1"
  if [[ -z "$resolved_sha" || "$resolved_sha" == "latest" ]]; then
    echo "error: refusing to write '$resolved_sha' to $DEPLOYED_FILE (need full Git SHA)" >&2
    return 1
  fi
  if [[ -f "$DEPLOYED_FILE" ]]; then
    cp -f "$DEPLOYED_FILE" "$PREVIOUS_FILE"
  fi
  printf '%s\n' "$resolved_sha" >"$DEPLOYED_FILE"
  echo "wrote $DEPLOYED_FILE ($resolved_sha)"
}

deploy_tag() {
  local tag="$1"
  local resolved
  if ! validate_tag "$tag"; then
    echo "error: invalid image tag '$tag'" >&2
    usage
  fi

  echo "==> Pulling ghcr.io/iamkylian/rt0705-videotheque-api:${tag}"
  IMAGE_TAG="$tag" "${COMPOSE[@]}" pull api

  echo "==> Starting api"
  IMAGE_TAG="$tag" "${COMPOSE[@]}" up -d api

  wait_healthy
  resolved="$(resolved_sha_from_health "$tag")"
  record_tags "$resolved"
  echo "deploy ok: pulled=${tag} deployed=${resolved}"
}

read_tag_file() {
  local path="$1"
  if [[ ! -f "$path" ]]; then
    return 1
  fi
  tr -d '[:space:]' <"$path"
}

TAG=""
ROLLBACK=0
if [[ $# -eq 0 ]]; then
  TAG="latest"
elif [[ $# -eq 1 && "$1" == "--rollback" ]]; then
  ROLLBACK=1
elif [[ $# -eq 1 ]]; then
  TAG="$1"
else
  usage
fi

if [[ "$ROLLBACK" -eq 1 ]]; then
  if [[ ! -f "$PREVIOUS_FILE" ]]; then
    echo "error: no $PREVIOUS_FILE — cannot rollback" >&2
    exit 1
  fi
  TAG="$(read_tag_file "$PREVIOUS_FILE" || true)"
  deployed=""
  if [[ -f "$DEPLOYED_FILE" ]]; then
    deployed="$(read_tag_file "$DEPLOYED_FILE" || true)"
  fi
  if [[ -z "$TAG" ]]; then
    echo "error: $PREVIOUS_FILE is empty — cannot rollback" >&2
    exit 1
  fi
  if [[ "$TAG" == "latest" ]]; then
    echo "error: $PREVIOUS_FILE is 'latest' (floating tag) — cannot rollback safely; redeploy an explicit Git SHA first" >&2
    exit 1
  fi
  if [[ -n "$deployed" && "$TAG" == "$deployed" ]]; then
    echo "error: $PREVIOUS_FILE equals $DEPLOYED_FILE ($TAG) — no older revision to restore" >&2
    exit 1
  fi
  echo "==> Rollback to previous tag: $TAG"
fi

deploy_tag "$TAG"
