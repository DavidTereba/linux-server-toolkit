#!/usr/bin/env bash

st_spam_learn() {
  local maildir="${1:-}" junk count
  st_require_root
  st_require_command sa-learn find
  if [[ -z "$maildir" ]]; then
    for p in /var/vmail /var/mail; do [[ -d "$p" ]] && { maildir="$p"; break; }; done
  fi
  [[ -n "$maildir" && -d "$maildir" ]] || { st_error 'Mail storage path not found. Usage: server-tools spam learn /absolute/mail/root'; return 1; }
  [[ "$maildir" == /* ]] || { st_error 'Mail root must be an absolute path.'; return 2; }
  junk="$maildir"
  count="$(find "$junk" -type f \( -path '*/.Junk/cur/*' -o -path '*/.Spam/cur/*' -o -path '*/Junk/cur/*' \) -print | wc -l | tr -d ' ')"
  [[ "$count" =~ ^[0-9]+$ ]] || count=0
  ((count > 0)) || { st_info "No messages found in recognized Junk/Spam Maildir folders under $maildir."; return 0; }
  st_info "Found approximately $count message(s) in Junk/Spam folders. Source files will not be deleted or moved."
  st_confirm 'Teach SpamAssassin using these existing Junk/Spam folders?' || { st_info 'Cancelled.'; return 0; }
  find "$junk" -type d \( -path '*/.Junk/cur' -o -path '*/.Spam/cur' -o -path '*/Junk/cur' \) -print0 |
    while IFS= read -r -d '' folder; do sa-learn --spam --progress --no-sync "$folder" || exit 1; done
}
