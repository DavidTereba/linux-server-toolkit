#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
PREFIX="/opt/linux-server-toolkit"
BIN_LINK="/usr/local/bin/server-tools"

if [[ "${EUID:-$(id -u)}" -ne 0 ]]; then echo "Run installer with sudo: sudo $0" >&2; exit 1; fi
[[ -r /etc/os-release ]] || { echo 'Cannot identify operating system (/etc/os-release missing).' >&2; exit 1; }
# shellcheck disable=SC1091
. /etc/os-release
case "${ID:-}" in debian|ubuntu) ;; *) echo "Unsupported OS: ${PRETTY_NAME:-unknown}; only Debian and Ubuntu are currently supported." >&2; exit 1 ;; esac
command -v bash >/dev/null || { echo 'Bash is required.' >&2; exit 1; }
command -v python3 >/dev/null || { echo 'Python 3 is required.' >&2; exit 1; }
command -v tar >/dev/null || { echo 'tar is required.' >&2; exit 1; }

[[ ! -L "$PREFIX" ]] || { echo "Refusing to install through symlinked prefix: $PREFIX" >&2; exit 1; }
install -d -m 0755 "$PREFIX" /etc/server-tools /var/log/server-tools
install -d -m 0700 /var/lib/server-tools /var/lib/server-tools/vault
# Replace only toolkit-owned program files; preserve state, backups and configuration.
rm -rf -- "${PREFIX:?}/bin" "${PREFIX:?}/lib" "${PREFIX:?}/modules" "${PREFIX:?}/config"
cp -a "$ROOT/bin" "$ROOT/lib" "$ROOT/modules" "$ROOT/config" "$PREFIX/"
chmod 0755 "$PREFIX/bin/server-tools"
chmod 0644 "$PREFIX/lib/"*.sh "$PREFIX/modules/"*.sh "$PREFIX/modules/vault.py"
if [[ -L "$BIN_LINK" || ! -e "$BIN_LINK" ]]; then ln -sfn "$PREFIX/bin/server-tools" "$BIN_LINK"; else echo "$BIN_LINK exists and is not a symlink; refusing to overwrite it." >&2; exit 1; fi
if [[ ! -e /etc/server-tools/config.conf ]]; then install -m 0600 "$ROOT/config/config.example" /etc/server-tools/config.conf; fi
chmod 0600 /etc/server-tools/config.conf
printf 'Installed Linux Server Toolkit to %s\n' "$PREFIX"
printf 'Run: server-tools doctor\n'
printf 'Vault encryption dependency: libsodium23 (install with: apt install libsodium23)\n'
printf 'Optional native TUI: sudo bash ./install-ui.sh (run from the project checkout)\n'
