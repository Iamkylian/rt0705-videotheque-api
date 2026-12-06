#!/bin/bash
# Persistent firewall on rt0705-backend:
# - UFW: SSH allowed, default deny incoming
# - DOCKER-USER (via /etc/ufw/after.rules): TCP/5000 only from frontend VM
# - systemd oneshot after docker.service: re-assert DOCKER-USER (Docker can recreate chains)
#
# Usage (on rt0705-backend):
#   sudo ./scripts/setup_persistent_firewall.sh
#   sudo ./scripts/setup_persistent_firewall.sh --uninstall
set -euo pipefail

FRONTEND_IP="${FRONTEND_IP:-10.11.14.77}"
API_PORT="${API_PORT:-5000}"
IFACE="${IFACE:-ens3}"
MARKER_BEGIN="# BEGIN RT0705-API-FILTER"
MARKER_END="# END RT0705-API-FILTER"
AFTER_RULES="/etc/ufw/after.rules"
SERVICE_PATH="/etc/systemd/system/rt0705-api-filter.service"
HELPER_PATH="/usr/local/sbin/rt0705-api-filter.sh"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ "${EUID}" -ne 0 ]]; then
  echo "Run as root: sudo $0" >&2
  exit 1
fi

uninstall() {
  echo "==> Removing RT0705 firewall pieces"
  systemctl disable --now rt0705-api-filter.service 2>/dev/null || true
  rm -f "${SERVICE_PATH}" "${HELPER_PATH}"
  systemctl daemon-reload

  if [[ -f "${AFTER_RULES}" ]] && grep -q "${MARKER_BEGIN}" "${AFTER_RULES}"; then
    cp -a "${AFTER_RULES}" "${AFTER_RULES}.bak.$(date +%Y%m%d%H%M%S)"
    sed -i "/${MARKER_BEGIN}/,/${MARKER_END}/d" "${AFTER_RULES}"
  fi

  # Best-effort live cleanup
  iptables -D DOCKER-USER -i "${IFACE}" -p tcp --dport "${API_PORT}" -s "${FRONTEND_IP}" -j ACCEPT 2>/dev/null || true
  iptables -D DOCKER-USER -i "${IFACE}" -p tcp --dport "${API_PORT}" -j DROP 2>/dev/null || true

  ufw --force reload || true
  echo "Uninstall done. UFW itself was left enabled (SSH rules untouched)."
}

if [[ "${1:-}" == "--uninstall" ]]; then
  uninstall
  exit 0
fi

echo "==> Installing UFW if needed"
apt-get update -qq
apt-get install -y -qq ufw

echo "==> Configuring UFW base policy (SSH first)"
ufw default deny incoming
ufw default allow outgoing
ufw allow OpenSSH || ufw allow 22/tcp
# Document intent in UFW (not sufficient alone for Docker published ports)
ufw allow from "${FRONTEND_IP}" to any port "${API_PORT}" proto tcp comment "RT0705 frontend to API" || true

echo "==> Installing persistent DOCKER-USER block into ${AFTER_RULES}"
cp -a "${AFTER_RULES}" "${AFTER_RULES}.bak.$(date +%Y%m%d%H%M%S)"
if grep -q "${MARKER_BEGIN}" "${AFTER_RULES}"; then
  sed -i "/${MARKER_BEGIN}/,/${MARKER_END}/d" "${AFTER_RULES}"
fi

# Rewrite snippet with current variables
{
  echo "${MARKER_BEGIN}"
  echo "# Persistent Docker-aware filter: only the frontend VM may reach published TCP/${API_PORT}."
  echo "*filter"
  echo ":DOCKER-USER - [0:0]"
  echo "-A DOCKER-USER -i ${IFACE} -p tcp --dport ${API_PORT} -s ${FRONTEND_IP} -j ACCEPT"
  echo "-A DOCKER-USER -i ${IFACE} -p tcp --dport ${API_PORT} -j DROP"
  echo "-A DOCKER-USER -j RETURN"
  echo "COMMIT"
  echo "${MARKER_END}"
} >> "${AFTER_RULES}"

# Keep a copy in the repo path for reference (optional source file)
cat > "${SCRIPT_DIR}/ufw-docker-user.rules" <<EOF
${MARKER_BEGIN}
# Persistent Docker-aware filter: only the frontend VM may reach published TCP/${API_PORT}.
*filter
:DOCKER-USER - [0:0]
-A DOCKER-USER -i ${IFACE} -p tcp --dport ${API_PORT} -s ${FRONTEND_IP} -j ACCEPT
-A DOCKER-USER -i ${IFACE} -p tcp --dport ${API_PORT} -j DROP
-A DOCKER-USER -j RETURN
COMMIT
${MARKER_END}
EOF

echo "==> Installing helper + systemd unit (re-apply after Docker starts)"
cat > "${HELPER_PATH}" <<EOF
#!/bin/bash
set -euo pipefail
FRONTEND_IP="${FRONTEND_IP}"
API_PORT="${API_PORT}"
IFACE="${IFACE}"
# Wait until Docker has created DOCKER-USER
for _ in \$(seq 1 30); do
  if iptables -L DOCKER-USER -n >/dev/null 2>&1; then
    break
  fi
  sleep 1
done
iptables -D DOCKER-USER -i "\${IFACE}" -p tcp --dport "\${API_PORT}" -s "\${FRONTEND_IP}" -j ACCEPT 2>/dev/null || true
iptables -D DOCKER-USER -i "\${IFACE}" -p tcp --dport "\${API_PORT}" -j DROP 2>/dev/null || true
iptables -I DOCKER-USER 1 -i "\${IFACE}" -p tcp --dport "\${API_PORT}" -s "\${FRONTEND_IP}" -j ACCEPT
iptables -I DOCKER-USER 2 -i "\${IFACE}" -p tcp --dport "\${API_PORT}" -j DROP
EOF
chmod 755 "${HELPER_PATH}"

cat > "${SERVICE_PATH}" <<EOF
[Unit]
Description=RT0705 restrict Docker-published API port to frontend VM
After=docker.service
Wants=docker.service

[Service]
Type=oneshot
ExecStart=${HELPER_PATH}
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable rt0705-api-filter.service

echo "==> Enabling / reloading UFW"
ufw --force enable
ufw reload

echo "==> Applying live DOCKER-USER rules now"
systemctl start rt0705-api-filter.service

echo
echo "Status:"
ufw status numbered | sed -n '1,30p' || true
echo
iptables -L DOCKER-USER -n -v --line-numbers | sed -n '1,20p' || true
echo
echo "Verify:"
echo "  From frontend (${FRONTEND_IP}): curl -sS --cacert /path/to/lab-ca.crt https://10.11.14.76:${API_PORT}/health"
echo "  From another host: should fail / time out"
echo "  SSH must still work: ssh rt0705-backend"
echo
echo "Uninstall later: sudo $0 --uninstall"
