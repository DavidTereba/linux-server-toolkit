#!/usr/bin/env bash

st_backup_paths() {
  st_require_command tar gzip sha256sum date flock
  (($# >= 1)) || { st_error 'Usage: server-tools backup paths PATH [PATH ...]'; return 2; }
  local path dir archive count=0 canonical
  local -a existing=()
  for path in "$@"; do
    [[ "$path" == /* ]] || { st_error "Backup paths must be absolute: $path"; return 2; }
    [[ -e "$path" ]] || { st_error "Requested path does not exist: $path"; return 1; }
    [[ -r "$path" ]] || { st_error "Requested path is not readable: $path"; return 1; }
    canonical="$(realpath -e -- "$path")" || { st_error "Cannot resolve path: $path"; return 1; }
    [[ "$canonical" != "/" ]] || { st_error "Backing up the entire root filesystem is not supported by this command."; return 2; }
    existing+=("${canonical#/}"); ((count+=1))
  done
  st_require_root
  dir="$(st_backup_dir files)"; st_prepare_backup_dir "$dir"
  archive="paths-$(st_timestamp).tar.gz"
  st_info "Creating archive of $count selected path(s) in $dir"
  if ! tar -czpf "$dir/$archive" -C / -- "${existing[@]}"; then rm -f -- "$dir/$archive"; st_error 'Archive creation failed; incomplete output removed.'; return 1; fi
  if ! st_verify_tar_gz "$dir/$archive"; then rm -f -- "$dir/$archive"; st_error 'Archive verification failed; output removed.'; return 1; fi
  st_write_manifest "$dir" "$archive"
  chmod 0600 "$dir/$archive"
  st_info "Verified backup: $dir/$archive"
}

st_backup_preset() {
  local preset="$1"; shift
  local -a paths=()
  local p
  case "$preset" in
    web) for p in /var/www /srv/www /var/www/vhosts; do [[ -e "$p" ]] && paths+=("$p"); done ;;
    mail) for p in /var/vmail /var/mail /var/spool/mail; do [[ -e "$p" ]] && paths+=("$p"); done ;;
    etc) paths+=(/etc) ;;
    *) st_error "Unknown backup preset: $preset"; return 2 ;;
  esac
  ((${#paths[@]})) || { st_error "No matching directories found for preset '$preset'. Specify a path explicitly."; return 1; }
  st_backup_paths "${paths[@]}"
}

st_backup_mysql() {
  st_require_root
  st_require_command gzip sha256sum
  local dump dir archive defaults_file user password host
  dump="$(st_detect_dump_command)" || { st_error 'MySQL/MariaDB dump utility not found. Install mariadb-client or default-mysql-client.'; return 1; }
  st_detect_mysql_command >/dev/null || { st_error 'MySQL/MariaDB client not found.'; return 1; }
  dir="$(st_backup_dir mysql)"; st_prepare_backup_dir "$dir"
  archive="mysql-all-$(st_timestamp).sql.gz"
  defaults_file="$(mktemp "${ST_STATE_DIR}/mysql-client.XXXXXX")"
  chmod 0600 "$defaults_file"
  user="${ST_MYSQL_USER:-root}"; host="${ST_MYSQL_HOST:-localhost}"
  [[ "$user" =~ ^[A-Za-z0-9_.@-]+$ && "$host" =~ ^[A-Za-z0-9_.:-]+$ ]] || { rm -f "$defaults_file"; st_error 'MySQL username/host contains unsupported characters.'; return 2; }
  {
    printf '[client]\nuser="%s"\nhost="%s"\n' "$user" "$host"
    if [[ "${ST_MYSQL_USE_VAULT:-0}" == "1" ]]; then
      password="$(st_vault_get "${ST_MYSQL_VAULT_KEY:-mysql.password}")" || { rm -f "$defaults_file"; st_error 'Could not read MySQL password from Vault.'; return 1; }
      [[ "$password" != *$'\n'* && "$password" != *$'\r'* ]] || { rm -f "$defaults_file"; unset password; st_error 'Vault password contains a newline and cannot be used in a MySQL option file.'; return 2; }
      password="${password//\\/\\\\}"; password="${password//\"/\\\"}"
      printf 'password="%s"\n' "$password"; unset password
    fi
  } > "$defaults_file"
  st_info "Starting MySQL/MariaDB dump using $dump (credentials are not passed on the process command line)."
  if ! "$dump" --defaults-extra-file="$defaults_file" --all-databases --single-transaction --routines --events --triggers --hex-blob | gzip -c > "$dir/$archive"; then
    rm -f "$defaults_file" "$dir/$archive"; st_error 'Database dump failed; incomplete output removed.'; return 1
  fi
  rm -f "$defaults_file"
  if ! gzip -t "$dir/$archive" || [[ ! -s "$dir/$archive" ]]; then st_error 'Database dump verification failed or output is empty.'; rm -f -- "$dir/$archive"; return 1; fi
  st_write_manifest "$dir" "$archive"; chmod 0600 "$dir/$archive"
  st_info "Verified database backup: $dir/$archive"
}

st_backup_verify() {
  local file="$1"
  [[ -f "$file" ]] || { st_error "Backup file not found: $file"; return 1; }
  case "$file" in *.tar.gz|*.tgz) st_verify_tar_gz "$file" ;; *.sql.gz) gzip -t "$file" ;; *) st_error 'Unknown backup format; supported: .tar.gz, .tgz, .sql.gz'; return 2 ;; esac
  if [[ -f "$file.sha256" ]]; then (cd "$(dirname "$file")" && sha256sum -c "$(basename "$file").sha256"); else st_warn 'No SHA-256 manifest found; format integrity passed but checksum was not checked.'; fi
}

st_backup_prune() {
  local days="${1:-30}" apply="${2:-}" root="$ST_BACKUP_ROOT"
  [[ "$days" =~ ^[1-9][0-9]*$ ]] || { st_error 'Retention days must be a positive integer.'; return 2; }
  [[ -d "$root" ]] || { st_info "No backup directory exists at $root."; return 0; }
  [[ "$root" == /* && "$(realpath -e -- "$root")" != "/" && -f "$root/.server-tools-backup-root" ]] || { st_error "Refusing cleanup: $root is not a marked Linux Server Toolkit backup directory."; return 1; }
  st_require_root
  st_info "Files older than $days days under $root (preview):"
  find "$root" -xdev -type f \( -name '*.tar.gz' -o -name '*.tgz' -o -name '*.sql.gz' -o -name '*.sha256' \) -mtime "+$days" -print
  if [[ "$apply" != '--apply' ]]; then st_info 'Dry run only. Add --apply to delete the listed files.'; return 0; fi
  st_confirm 'Permanently delete the listed old backup files?' || { st_info 'Cancelled.'; return 0; }
  find "$root" -xdev -type f \( -name '*.tar.gz' -o -name '*.tgz' -o -name '*.sql.gz' -o -name '*.sha256' \) -mtime "+$days" -delete
  st_info 'Retention cleanup completed.'
}
