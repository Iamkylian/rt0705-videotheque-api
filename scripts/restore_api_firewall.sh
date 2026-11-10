#!/bin/bash
# Restore API firewall to frontend-only (remove temporary PC/VPN clients).
# Usage: sudo ./scripts/restore_api_firewall.sh
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ALLOW_FILE="/etc/rt0705/api-clients.allow"
API_PORT="${API_PORT:-5000}"

if [[ "${EUID}" -ne 0 ]]; then
  echo "Run as root: sudo $0" >&2
  exit 1
fi

echo "==> Removing temporary API client allows"
if [[ -f "${ALLOW_FILE}" ]]; then
  while read -r ip; do
    [[ -z "${ip}" ]] && continue
    # Delete matching UFW rules by scanning numbered status (best effort)
    mapfile -t rules < <(ufw status numbered | sed -n "s/^\[\([0-9]\+\)\].*${API_PORT}\/tcp.*${ip}.*/\1/p" | tac)
    for n in "${rules[@]:-}"; do
      [[ -n "${n}" ]] && yes | ufw delete "${n}" >/dev/null 2>&1 || true
    done
  done < "${ALLOW_FILE}"
  : > "${ALLOW_FILE}"
fi

echo "==> Reinstalling frontend-only persistent firewall"
FRONTEND_IP="${FRONTEND_IP:-10.11.14.77}" API_PORT="${API_PORT}" \
  "${SCRIPT_DIR}/setup_persistent_firewall.sh"

echo "Restored: only frontend 10.11.14.77 -> :${API_PORT}"
