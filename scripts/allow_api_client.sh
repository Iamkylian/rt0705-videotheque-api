#!/bin/bash
# Temporarily allow an extra client IP to reach the API on TCP/5000.
# Typical use: your PC on the RemoteLabz VPN during manual tests.
#
# Usage (rt0705-backend):
#   sudo ./scripts/allow_api_client.sh                 # uses SSH_CONNECTION source if present
#   sudo ./scripts/allow_api_client.sh 10.8.0.13
# Restore frontend-only later:
#   sudo ./scripts/restore_api_firewall.sh
set -euo pipefail

FRONTEND_IP="${FRONTEND_IP:-10.11.14.77}"
API_PORT="${API_PORT:-5000}"
IFACE="${IFACE:-ens3}"
ALLOW_FILE="/etc/rt0705/api-clients.allow"
HELPER_PATH="/usr/local/sbin/rt0705-api-filter.sh"
MARKER_BEGIN="# BEGIN RT0705-API-FILTER"
MARKER_END="# END RT0705-API-FILTER"
AFTER_RULES="/etc/ufw/after.rules"

if [[ "${EUID}" -ne 0 ]]; then
  echo "Run as root: sudo $0 [IP]" >&2
  exit 1
fi

detect_ip() {
  if [[ -n "${SSH_CONNECTION:-}" ]]; then
    awk '{print $1}' <<<"${SSH_CONNECTION}"
    return
  fi
  return 1
}

CLIENT_IP="${1:-}"
if [[ -z "${CLIENT_IP}" ]]; then
  CLIENT_IP="$(detect_ip || true)"
fi
if [[ -z "${CLIENT_IP}" ]]; then
  echo "Usage: sudo $0 <client-ip>" >&2
  echo "Could not auto-detect IP from SSH_CONNECTION." >&2
  exit 2
fi

if [[ ! "${CLIENT_IP}" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
  echo "Invalid IPv4: ${CLIENT_IP}" >&2
  exit 2
fi

mkdir -p /etc/rt0705
touch "${ALLOW_FILE}"
chmod 644 "${ALLOW_FILE}"

if ! grep -qxF "${CLIENT_IP}" "${ALLOW_FILE}"; then
  echo "${CLIENT_IP}" >> "${ALLOW_FILE}"
fi

echo "==> Allowing ${CLIENT_IP} -> TCP/${API_PORT}"
ufw allow from "${CLIENT_IP}" to any port "${API_PORT}" proto tcp comment "RT0705 temp client ${CLIENT_IP}" || true

# Rebuild DOCKER-USER persistent block: frontend + extras, then DROP
if [[ -f "${AFTER_RULES}" ]]; then
  cp -a "${AFTER_RULES}" "${AFTER_RULES}.bak.$(date +%Y%m%d%H%M%S)"
  if grep -q "${MARKER_BEGIN}" "${AFTER_RULES}"; then
    sed -i "/${MARKER_BEGIN}/,/${MARKER_END}/d" "${AFTER_RULES}"
  fi
fi

{
  echo "${MARKER_BEGIN}"
  echo "# frontend + temporary clients; DROP other sources on ${IFACE}:${API_PORT}"
  echo "*filter"
  echo ":DOCKER-USER - [0:0]"
  echo "-A DOCKER-USER -i ${IFACE} -p tcp --dport ${API_PORT} -s ${FRONTEND_IP} -j ACCEPT"
  while read -r ip; do
    [[ -z "${ip}" || "${ip}" == "${FRONTEND_IP}" ]] && continue
    echo "-A DOCKER-USER -i ${IFACE} -p tcp --dport ${API_PORT} -s ${ip} -j ACCEPT"
  done < "${ALLOW_FILE}"
  echo "-A DOCKER-USER -i ${IFACE} -p tcp --dport ${API_PORT} -j DROP"
  echo "-A DOCKER-USER -j RETURN"
  echo "COMMIT"
  echo "${MARKER_END}"
} >> "${AFTER_RULES}"

# Update helper used by systemd after Docker starts
cat > "${HELPER_PATH}" <<EOF
#!/bin/bash
set -euo pipefail
FRONTEND_IP="${FRONTEND_IP}"
API_PORT="${API_PORT}"
IFACE="${IFACE}"
ALLOW_FILE="${ALLOW_FILE}"
for _ in \$(seq 1 30); do
  iptables -L DOCKER-USER -n >/dev/null 2>&1 && break
  sleep 1
done
# Clear previous RT0705-ish rules for this port on IFACE (best effort)
while iptables -D DOCKER-USER -i "\${IFACE}" -p tcp --dport "\${API_PORT}" -j DROP 2>/dev/null; do :; done
while iptables -D DOCKER-USER -i "\${IFACE}" -p tcp --dport "\${API_PORT}" -s "\${FRONTEND_IP}" -j ACCEPT 2>/dev/null; do :; done
if [[ -f "\${ALLOW_FILE}" ]]; then
  while read -r ip; do
    [[ -z "\${ip}" ]] && continue
    while iptables -D DOCKER-USER -i "\${IFACE}" -p tcp --dport "\${API_PORT}" -s "\${ip}" -j ACCEPT 2>/dev/null; do :; done
  done < "\${ALLOW_FILE}"
fi
iptables -I DOCKER-USER 1 -i "\${IFACE}" -p tcp --dport "\${API_PORT}" -s "\${FRONTEND_IP}" -j ACCEPT
idx=2
if [[ -f "\${ALLOW_FILE}" ]]; then
  while read -r ip; do
    [[ -z "\${ip}" || "\${ip}" == "\${FRONTEND_IP}" ]] && continue
    iptables -I DOCKER-USER "\${idx}" -i "\${IFACE}" -p tcp --dport "\${API_PORT}" -s "\${ip}" -j ACCEPT
    idx=\$((idx + 1))
  done < "\${ALLOW_FILE}"
fi
iptables -I DOCKER-USER "\${idx}" -i "\${IFACE}" -p tcp --dport "\${API_PORT}" -j DROP
EOF
chmod 755 "${HELPER_PATH}"

ufw reload || true
systemctl restart rt0705-api-filter.service || "${HELPER_PATH}"

echo
echo "Allowed clients file (${ALLOW_FILE}):"
cat "${ALLOW_FILE}" || true
echo
iptables -L DOCKER-USER -n -v --line-numbers | sed -n '1,25p' || true
echo
echo "Test from your PC:"
echo "  curl -sS --cacert certs/lab-ca.crt https://10.11.14.76:${API_PORT}/health"
echo "Restore frontend-only later:"
echo "  sudo $(dirname "$0")/restore_api_firewall.sh"
