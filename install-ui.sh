#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "$0")" && pwd -P)"
PREFIX="/opt/linux-server-toolkit"

if [[ "$(id -u)" -ne 0 ]]; then
  echo "Run the UI installer with sudo: sudo $0" >&2
  exit 1
fi
[[ -x "$PREFIX/bin/server-tools" ]] || {
  echo "Linux Server Toolkit is not installed at $PREFIX. Run sudo ./install.sh first." >&2
  exit 1
}
command -v python3 >/dev/null || { echo "Python 3 is required." >&2; exit 1; }

if ! python3 -m venv --help >/dev/null 2>&1; then
  echo "Python venv support is missing. Install it with: apt-get install python3-venv" >&2
  exit 1
fi

python3 -m venv "$PREFIX/.venv"
"$PREFIX/.venv/bin/python" -m pip install --upgrade pip
"$PREFIX/.venv/bin/python" -m pip install --upgrade -r "$ROOT/requirements-ui.txt"
echo "Textual UI installed. Launch it with: sudo server-tools ui"
