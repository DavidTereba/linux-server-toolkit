#!/usr/bin/env bash

st_maintenance_updates() {
  st_require_command apt-get
  st_info 'Refreshing package indexes (this changes local apt metadata only).'
  st_require_root
  apt-get update
  st_info 'Available upgrades (simulation):'
  apt-get -s upgrade
}
st_maintenance_upgrade() {
  st_require_command apt-get
  st_require_root
  [[ "${1:-}" == '--apply' ]] || { st_error 'Usage: server-tools maintenance upgrade --apply'; return 2; }
  st_info 'Reviewing the proposed package changes:'
  apt-get -s upgrade
  st_confirm 'Apply regular package upgrades now? This does not run dist-upgrade or reboot.' || { st_info 'Cancelled.'; return 0; }
  DEBIAN_FRONTEND=noninteractive apt-get upgrade
}
