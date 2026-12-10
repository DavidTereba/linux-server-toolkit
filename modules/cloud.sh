#!/usr/bin/env bash

st_cloud_check() {
  st_has_command rclone || { st_error 'rclone is not installed. Install it separately; cloud support is optional.'; return 1; }
  local remote="$1"
  [[ "$remote" == *:* ]] || { st_error 'Remote must use rclone syntax, for example remote:server-backups/host.'; return 2; }
  rclone listremotes | grep -Fxq "${remote%%:*}:" || { st_error "rclone remote '${remote%%:*}' is not configured for this user."; return 1; }
}
st_cloud_push_vault() {
  local file="$1" remote="$2"
  [[ -f "$file" ]] || { st_error "Snapshot not found: $file"; return 1; }
  [[ "$file" == *.vault ]] || { st_error 'Only encrypted .vault snapshots may be uploaded by this command.'; return 2; }
  st_cloud_check "$remote" || return $?
  st_info "Uploading encrypted Vault snapshot to $remote (ciphertext only)."
  rclone copyto --immutable --checkers 2 --transfers 1 "$file" "${remote%/}/$(basename "$file")"
  local local_hash remote_hash
  local_hash="$(sha256sum "$file" | awk '{print $1}')"
  remote_hash="$(rclone cat "${remote%/}/$(basename "$file")" | sha256sum | awk '{print $1}')"
  [[ -n "$remote_hash" && "$local_hash" == "$remote_hash" ]] || { st_error 'Remote checksum verification failed.'; return 1; }
  st_info 'Remote snapshot checksum verified.'
}
