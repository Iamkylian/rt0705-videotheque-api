#!/bin/bash
# Compatibility wrapper: persistent UFW + DOCKER-USER firewall.
# Prefer: sudo ./scripts/setup_persistent_firewall.sh
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "${SCRIPT_DIR}/setup_persistent_firewall.sh" "$@"
