#!/usr/bin/env bash

st_network_speedtest() {
  if st_has_command speedtest; then
    st_info 'Using the installed speedtest command.'
    speedtest
  elif st_has_command speedtest-cli; then
    st_info 'Using the installed speedtest-cli command.'
    speedtest-cli
  else
    st_error 'No speedtest client is installed. Install Ookla speedtest or python3-speedtest-cli separately.'
    return 1
  fi
}

st_session_command() {
  local action="$1" name="${2:-}"
  st_has_command screen || { st_error 'GNU screen is not installed; session helper is unavailable.'; return 1; }
  case "$action" in
    new|attach)
      [[ "$name" =~ ^[A-Za-z0-9._-]{1,64}$ ]] || { st_error 'Session name must use 1–64 letters, numbers, dot, underscore or hyphen.'; return 2; }
      if [[ "$action" == new ]]; then screen -S "$name"; else screen -r "$name"; fi
      ;;
    list) screen -ls ;;
    *) st_error 'Usage: server-tools session list|new NAME|attach NAME'; return 2 ;;
  esac
}

st_ispconfig_update() {
  local script="${ST_ISPCONFIG_SERVER_SCRIPT:-/usr/local/ispconfig/server/server.sh}"
  [[ -f "$script" && -x "$script" ]] || { st_error "ISPConfig server update script not found or not executable: $script. Set ST_ISPCONFIG_SERVER_SCRIPT if installed elsewhere."; return 1; }
  st_require_root
  st_confirm 'Run the installed ISPConfig server update script?' || { st_info 'Cancelled.'; return 0; }
  "$script"
}

st_security_scan() {
  local target="${1:-}" logdir="${ST_LOG_DIR:-/var/log/server-tools}" logfile
  st_has_command clamscan || { st_error 'ClamAV clamscan is not installed. Install clamav if you want to use this optional module.'; return 1; }
  [[ "$target" == /* && -e "$target" ]] || { st_error 'Provide an existing absolute path to scan.'; return 2; }
  st_require_root
  install -d -m 0700 -- "$logdir"
  logfile="$logdir/clamav-$(st_timestamp)-$$.log"
  st_info "Scanning $target. No files will be moved or deleted. Log: $logfile"
  local rc=0
  if clamscan --recursive --infected --log="$logfile" -- "$target"; then rc=0; else rc=$?; fi
  chmod 0600 "$logfile" 2>/dev/null || true
  case "$rc" in
    0) st_info 'Scan completed; no infected files were reported.' ;;
    1) st_warn 'Scan completed; one or more infected files were reported. No automatic quarantine was performed.' ;;
    *) st_error "ClamAV scan failed with exit code $rc." ;;
  esac
  return "$rc"
}
