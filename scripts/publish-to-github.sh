#!/usr/bin/env bash
set -Eeuo pipefail

REPOSITORY_URL="${SERVER_TOOLKIT_REPOSITORY_URL:-https://github.com/DavidTereba/linux-server-toolkit.git}"
BRANCH="main"
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
TMP="$(mktemp -d)"
cleanup() { rm -rf -- "$TMP"; }
trap cleanup EXIT

command -v git >/dev/null 2>&1 || { echo 'Git is required.' >&2; exit 1; }
command -v rsync >/dev/null 2>&1 || { echo 'rsync is required.' >&2; exit 1; }
command -v python3 >/dev/null 2>&1 || { echo 'Python 3 is required.' >&2; exit 1; }

# Refuse to publish local runtime material, credentials or private keys.
if find "$ROOT" -type f \( -name '.env' -o -name '.env.*' -o -name '*.pem' -o -name '*.key' -o -name '*.p12' -o -name '*.pfx' -o -name '*.vault' -o -name '*.sqlite' -o -name '*.sqlite3' -o -name '*.sql.gz' -o -name '*.dump' -o -name 'cookie.txt' -o -name 'secret.txt' \) -print -quit | grep -q .; then
  echo 'Refusing to publish: a local secret, key, Vault, database or backup file was found.' >&2
  exit 1
fi

# High-confidence credential patterns; do not print matching lines or values.
if grep -RIlE --exclude-dir=.git --exclude='*.pyc' -- \
  '-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----|\bgh[pousr]_[A-Za-z0-9]{20,}\b|\bAKIA[0-9A-Z]{16}\b|\bxox[baprs]-[A-Za-z0-9-]{15,}\b|https?://[^/[:space:]@:]+:[^/[:space:]@]+@' \
  "$ROOT" >/dev/null; then
  echo 'Refusing to publish: a high-confidence credential pattern was found. Review locally without sharing the value.' >&2
  exit 1
fi

git clone --branch "$BRANCH" "$REPOSITORY_URL" "$TMP/repo"
rsync -a --exclude='.git/' --exclude='__pycache__/' --exclude='*.pyc' --exclude='.DS_Store' "$ROOT/" "$TMP/repo/"

cd "$TMP/repo"
bash -n install.sh uninstall.sh bin/server-tools lib/*.sh modules/*.sh tests/*.sh

# The toolkit targets Linux. The smoke suite exercises Linux-specific utilities
# (flock, sha256sum, GNU stat). Never run it on macOS or other non-Linux hosts.
# GitHub Actions runs the complete suite on Ubuntu for every published commit.
HOST_OS="$(uname -s 2>/dev/null || printf 'unknown')"
printf 'Publisher host OS: %s\n' "$HOST_OS"
case "$HOST_OS" in
  Linux)
    ./tests/smoke.sh
    ;;
  *)
    echo "Skipping Linux-only smoke tests on $HOST_OS; GitHub Actions will run them on Ubuntu."
    ;;
esac

# The Vault tests need libsodium. Run them locally when the shared library is
# available; the Ubuntu CI job always runs them as part of the full suite.
if python3 -c 'import ctypes.util, sys; sys.exit(0 if ctypes.util.find_library("sodium") else 1)'; then
  python3 -m unittest discover -s tests -p 'test_*.py'
else
  echo 'libsodium not found locally: skipping Vault tests; GitHub Actions will run them on Ubuntu.'
fi

git add -A
git diff --cached --check

if git diff --cached --quiet; then
  echo 'GitHub repository already matches this project; nothing to publish.'
  exit 0
fi

if [[ -z "$(git config user.name || true)" || -z "$(git config user.email || true)" ]]; then
  echo 'Configure git user.name and user.email on this machine before publishing.' >&2
  exit 1
fi

git commit -m 'Add working Linux Server Toolkit implementation'
git push origin "$BRANCH"
echo 'Published successfully.'
