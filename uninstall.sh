#!/usr/bin/env bash
set -Eeuo pipefail
[[ "${EUID:-$(id -u)}" -eq 0 ]] || { echo 'Run with sudo.' >&2; exit 1; }
PREFIX="/opt/linux-server-toolkit"
BIN_LINK="/usr/local/bin/server-tools"
if [[ -L "$BIN_LINK" && "$(readlink -f "$BIN_LINK" 2>/dev/null || true)" == "$PREFIX/bin/server-tools" ]]; then rm -f -- "$BIN_LINK"; fi
rm -rf -- "$PREFIX"
cat <<'MSG'
Program files removed.
Configuration (/etc/server-tools), logs (/var/log/server-tools), Vault/state
(/var/lib/server-tools) and backups (/var/backups/server-tools) were preserved.
Remove those directories manually only after separately verifying their contents.
MSG
