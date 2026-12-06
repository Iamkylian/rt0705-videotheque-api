#!/bin/bash
# Restore API firewall to frontend-only (remove temporary PC/VPN clients).
# Usage: sudo ./scripts/restore_api_firewall.sh
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ALLOW_FILE="/etc/rt0705/api-clients.allow"
API_PORT="${API_PORT:-5000}"
FRONTEND_IP="${FRONTEND_IP:-10.11.14.77}"

if [[ "${EUID}" -ne 0 ]]; then
  echo "Run as root: sudo $0" >&2
  exit 1
fi

delete_ufw_from_ip() {
  local ip="$1"
  # Prefer exact rule delete (works even if numbering / spacing differs).
  ufw delete allow from "${ip}" to any port "${API_PORT}" proto tcp >/dev/null 2>&1 || true
  # Also sweep numbered rules: ufw prints "[ 3]" with optional spaces.
  local n
  while true; do
    n="$(
      ufw status numbered 2>/dev/null \
        | sed -n "s/^\[\s*\([0-9]\+\)\].*${API_PORT}\/tcp.*${ip}.*/\1/p" \
        | head -n1
    )"
    [[ -z "${n}" ]] && break
    yes | ufw delete "${n}" >/dev/null 2>&1 || break
  done
}

echo "==> Removing temporary API client allows"
ips=()
if [[ -f "${ALLOW_FILE}" ]]; then
  while read -r ip; do
    [[ -z "${ip}" ]] && continue
    ips+=("${ip}")
  done < "${ALLOW_FILE}"
fi
# Always scrub known leftover temp rule from the PLAN (VPN PC).
ips+=("10.8.0.13")

# Unique IPs
declare -A seen=()
for ip in "${ips[@]}"; do
  [[ -n "${seen[$ip]:-}" ]] && continue
  seen[$ip]=1
  [[ "${ip}" == "${FRONTEND_IP}" ]] && continue
  echo "    drop UFW allow ${ip} -> :${API_PORT}"
  delete_ufw_from_ip "${ip}"
done

if [[ -f "${ALLOW_FILE}" ]]; then
  : > "${ALLOW_FILE}"
fi

echo "==> Reinstalling frontend-only persistent firewall"
FRONTEND_IP="${FRONTEND_IP}" API_PORT="${API_PORT}" \
  "${SCRIPT_DIR}/setup_persistent_firewall.sh"

echo "==> Post-check (UFW must not list temp clients)"
ufw status numbered | sed -n '1,40p' || true

echo "Restored: only frontend ${FRONTEND_IP} -> :${API_PORT}"
