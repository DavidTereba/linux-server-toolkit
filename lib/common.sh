#!/usr/bin/env bash

ST_NAME="Linux Server Toolkit"
ST_VERSION="0.2.0-dev"
ST_CONFIG_FILE="${ST_CONFIG_FILE:-/etc/server-tools/config.conf}"
ST_BACKUP_ROOT="${ST_BACKUP_ROOT:-/var/backups/server-tools}"
ST_LOG_DIR="${ST_LOG_DIR:-/var/log/server-tools}"
ST_STATE_DIR="${ST_STATE_DIR:-/var/lib/server-tools}"

st_info()  { printf '[INFO] %s\n' "$*"; }
st_warn()  { printf '[WARN] %s\n' "$*" >&2; }
st_error() { printf '[ERROR] %s\n' "$*" >&2; }
st_has_command() { command -v -- "$1" >/dev/null 2>&1; }
st_is_root() { [[ "${EUID:-$(id -u)}" -eq 0 ]]; }
st_require_root() { st_is_root || { st_error 'This operation requires root privileges. Re-run it with sudo.'; return 1; }; }
st_require_command() {
  local cmd
  for cmd in "$@"; do
    if ! st_has_command "$cmd"; then
      st_error "Required command not found: $cmd"
      st_error "On Debian/Ubuntu, the package may be: $(st_package_hint "$cmd")"
      return 1
    fi
  done
}
st_package_hint() {
  case "$1" in
    python3) printf 'python3' ;; tar) printf 'tar' ;; gzip) printf 'gzip' ;;
    sha256sum) printf 'coreutils' ;; mysqldump|mariadb-dump|mysql) printf 'mariadb-client or default-mysql-client' ;;
    certbot) printf 'certbot' ;; sa-learn|spamassassin) printf 'spamassassin' ;;
    rclone) printf 'rclone' ;; systemctl) printf 'systemd' ;; *) printf 'search your distribution packages' ;;
  esac
}
st_os_release() {
  if [[ -r /etc/os-release ]]; then
    # shellcheck disable=SC1091
    . /etc/os-release
    printf '%s|%s|%s\n' "${ID:-unknown}" "${VERSION_ID:-unknown}" "${PRETTY_NAME:-unknown}"
  else printf 'unknown|unknown|unknown\n'; fi
}
st_supported_os() {
  local id version pretty
  IFS='|' read -r id version pretty < <(st_os_release)
  case "$id" in debian|ubuntu) return 0 ;; *) st_error "Unsupported distribution: $pretty. Initial support is Debian and Ubuntu."; return 1 ;; esac
}
st_config_load() {
  if [[ -f "$ST_CONFIG_FILE" ]]; then
    [[ -r "$ST_CONFIG_FILE" ]] || { st_error "Configuration is not readable: $ST_CONFIG_FILE"; return 1; }
    # shellcheck disable=SC1090
    . "$ST_CONFIG_FILE"
  fi
}
st_require_root_for_path() {
  local path="$1"
  [[ -e "$path" ]] || { st_error "Path does not exist: $path"; return 1; }
  [[ -r "$path" ]] || { st_error "Path is not readable: $path"; return 1; }
}
st_timestamp() { date '+%Y%m%d-%H%M%S'; }
st_backup_dir() {
  local category="$1" stamp
  stamp="$(st_timestamp)"
  printf '%s/%s/%s-%s\n' "$ST_BACKUP_ROOT" "$category" "$stamp" "$$"
}
st_prepare_backup_dir() {
  local dir="$1"
  install -d -m 0700 -- "$dir"
  install -d -m 0700 -- "$ST_BACKUP_ROOT"
  : > "$ST_BACKUP_ROOT/.server-tools-backup-root"
  chmod 0600 "$ST_BACKUP_ROOT/.server-tools-backup-root"
}
st_write_manifest() {
  local dir="$1" file="$2"
  (cd -- "$dir" && sha256sum -- "$file" > "$file.sha256")
  chmod 0600 "$dir/$file.sha256"
}
st_verify_tar_gz() { gzip -t -- "$1" && tar -tzf "$1" >/dev/null; }
st_confirm() {
  local prompt="${1:-Continue?}" answer
  # The Textual UI has already shown an explicit native confirmation dialog.
  # This is scoped to the child process launched by that UI, never enabled by default.
  if [[ "${ST_UI_CONFIRMED:-0}" == "1" ]]; then
    st_info 'Confirmation received from the interactive UI.'
    return 0
  fi
  [[ -t 0 ]] || { st_error 'Confirmation requires an interactive terminal. Use the interactive UI or a supported explicit confirmation option.'; return 1; }
  read -r -p "$prompt [y/N] " answer
  [[ "$answer" == [yY] || "$answer" == [yY][eE][sS] ]]
}
st_lock_run() {
  local name="$1"; shift
  install -d -m 0700 -- "$ST_STATE_DIR/locks"
  if ! st_has_command flock; then st_error 'flock is required for safe concurrent execution (util-linux).'; return 1; fi
  exec 9>"$ST_STATE_DIR/locks/$name.lock"
  flock -n 9 || { st_error "Another $name operation is already running."; return 1; }
  "$@"
}
st_detect_dump_command() {
  if st_has_command mariadb-dump; then printf 'mariadb-dump';
  elif st_has_command mysqldump; then printf 'mysqldump';
  else return 1; fi
}
st_detect_mysql_command() {
  if st_has_command mariadb; then printf 'mariadb';
  elif st_has_command mysql; then printf 'mysql';
  else return 1; fi
}
st_vault_get() {
  local key="$1" helper="$ST_INSTALL_ROOT/lib/vault.py"
  [[ -r "$helper" ]] || { st_error 'Vault helper is not installed.'; return 1; }
  python3 "$helper" get "$key"
}
st_vault_helper() { printf '%s/lib/vault.py\n' "$ST_INSTALL_ROOT"; }
