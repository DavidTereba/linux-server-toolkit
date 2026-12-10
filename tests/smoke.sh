#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
for f in "$ROOT/install.sh" "$ROOT/uninstall.sh" "$ROOT/bin/server-tools" "$ROOT/lib/"*.sh "$ROOT/modules/"*.sh; do bash -n "$f"; done
python3 -m py_compile "$ROOT/modules/vault.py"
"$ROOT/bin/server-tools" help >/dev/null
"$ROOT/bin/server-tools" system info >/dev/null
# Missing optional programs must fail cleanly with actionable messages.
if PATH=/usr/bin:/bin "$ROOT/bin/server-tools" ssl status >/dev/null 2>&1; then
  : # Certbot may exist on the test host.
else
  rc=$?
  [[ "$rc" -ne 127 ]] || { echo 'SSL module leaked command-not-found.' >&2; exit 1; }
fi
# Backup operations are tested only inside a temporary directory.
tmp="$(mktemp -d)"
trap 'rm -rf -- "$tmp"' EXIT
mkdir -p "$tmp/source/sub"
printf 'test-data\n' > "$tmp/source/sub/file.txt"
# Mock optional database client commands so no real database is contacted.
mkdir -p "$tmp/mock-bin"
cat > "$tmp/mock-bin/mysql" <<'MOCK'
#!/usr/bin/env bash
exit 0
MOCK
cat > "$tmp/mock-bin/mysqldump" <<'MOCK'
#!/usr/bin/env bash
[[ "${1:-}" == --defaults-extra-file=* ]] || exit 8
file="${1#--defaults-extra-file=}"
[[ -r "$file" && "$(stat -c '%a' "$file")" == 600 ]] || exit 9
printf 'CREATE DATABASE test;\n'
MOCK
chmod +x "$tmp/mock-bin/mysql" "$tmp/mock-bin/mysqldump"
PATH="$tmp/mock-bin:$PATH" ST_BACKUP_ROOT="$tmp/backups" ST_STATE_DIR="$tmp/state" ST_CONFIG_FILE="$tmp/no-config" \
  "$ROOT/bin/server-tools" backup mysql
mysql_archive="$(find "$tmp/backups/mysql" -type f -name '*.sql.gz' -print -quit)"
[[ -n "$mysql_archive" ]]
gzip -t "$mysql_archive"
ST_BACKUP_ROOT="$tmp/backups" ST_STATE_DIR="$tmp/state" ST_CONFIG_FILE="$tmp/no-config" \
  "$ROOT/bin/server-tools" backup paths "$tmp/source"
archive="$(find "$tmp/backups" -type f -name '*.tar.gz' -print -quit)"
[[ -n "$archive" ]]
ST_BACKUP_ROOT="$tmp/backups" ST_STATE_DIR="$tmp/state" ST_CONFIG_FILE="$tmp/no-config" \
  "$ROOT/bin/server-tools" backup verify "$archive" >/dev/null
printf 'Smoke tests passed.\n'
