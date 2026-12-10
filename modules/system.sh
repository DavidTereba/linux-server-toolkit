#!/usr/bin/env bash

st_system_info() {
  local id version pretty
  IFS='|' read -r id version pretty < <(st_os_release)
  printf '\n%s %s\nOS:       %s\nKernel:   %s\nHostname: %s\n' "$ST_NAME" "$ST_VERSION" "$pretty" "$(uname -sr 2>/dev/null || echo unavailable)" "$(hostname 2>/dev/null || echo unavailable)"
  if st_has_command uptime; then uptime; fi
  if st_has_command df; then df -hP; fi
  if st_has_command free; then free -h; fi
  if st_has_command ip; then ip -brief address 2>/dev/null || true; fi
}

st_doctor() {
  local id version pretty failed=0 cmd
  IFS='|' read -r id version pretty < <(st_os_release)
  st_info "Operating system: $pretty"
  case "$id" in debian|ubuntu) st_info 'Supported distribution family.' ;; *) st_warn 'Distribution is outside initial support.'; failed=1 ;; esac
  for cmd in bash awk sed grep find tar gzip date uname python3 sha256sum flock realpath; do
    if st_has_command "$cmd"; then printf '  [OK]      %s\n' "$cmd"; else printf '  [MISSING] %s (package hint: %s)\n' "$cmd" "$(st_package_hint "$cmd")"; failed=1; fi
  done
  for cmd in mysqldump mariadb-dump certbot sa-learn rclone; do
    if st_has_command "$cmd"; then printf '  [OPTIONAL] %s available\n' "$cmd"; else printf '  [OPTIONAL] %s not installed; related module will be unavailable\n' "$cmd"; fi
  done
  if st_is_root; then st_info 'Running with root privileges.'; else st_info 'Running without root privileges; only permitted read-only operations are available.'; fi
  if st_has_command systemctl; then st_info 'systemctl available.'; else st_warn 'systemctl absent; service-management checks unavailable.'; fi
  if python3 -c 'import ctypes.util,sys; sys.exit(0 if ctypes.util.find_library("sodium") else 1)' 2>/dev/null; then st_info 'libsodium available for Vault encryption.'; else st_warn 'libsodium not found; Vault requires libsodium23 (Debian/Ubuntu package).'; fi
  return "$failed"
}

st_diagnostics() {
  st_system_info
  printf '\nFilesystem capacity:\n'
  if st_has_command df; then df -hP; fi
  printf '\nTop-level memory information:\n'
  if [[ -r /proc/meminfo ]]; then sed -n '1,6p' /proc/meminfo; else st_warn '/proc/meminfo unavailable.'; fi
  printf '\nFailed services (if systemd is available):\n'
  if st_has_command systemctl; then systemctl --failed --no-pager 2>/dev/null || true; else printf 'Not checked: systemctl unavailable.\n'; fi
}
