#!/usr/bin/env bash

st_ssl_status() {
  if ! st_has_command certbot; then st_error 'Certbot is not installed. SSL module is unavailable (package: certbot).'; return 1; fi
  certbot certificates
}
st_ssl_renew() {
  local mode="${1:---dry-run}"
  if ! st_has_command certbot; then st_error 'Certbot is not installed.'; return 1; fi
  if [[ "$mode" == '--dry-run' ]]; then st_info 'Running Certbot renewal simulation; no live certificates will be changed.'; certbot renew --dry-run; return $?; fi
  [[ "$mode" == '--apply' ]] || { st_error 'Usage: server-tools ssl renew [--dry-run|--apply]'; return 2; }
  st_require_root
  st_confirm 'Run live Certbot renewal now?' || { st_info 'Cancelled.'; return 0; }
  certbot renew
}


st_ssl_issue() {
  local webroot="" email="" domain
  local -a domains=()
  while (($#)); do
    case "$1" in
      --webroot) [[ -n "${2:-}" ]] || { st_error 'Missing value for --webroot'; return 2; }; webroot="$2"; shift 2 ;;
      --email) [[ -n "${2:-}" ]] || { st_error 'Missing value for --email'; return 2; }; email="$2"; shift 2 ;;
      --domain) [[ -n "${2:-}" ]] || { st_error 'Missing value for --domain'; return 2; }; domains+=("$2"); shift 2 ;;
      *) st_error "Unknown SSL issue option: $1"; return 2 ;;
    esac
  done
  st_has_command certbot || { st_error 'Certbot is not installed.'; return 1; }
  [[ "$webroot" == /* && -d "$webroot" ]] || { st_error 'Provide an existing absolute webroot using --webroot.'; return 2; }
  [[ "$email" == *@*.* ]] || { st_error 'Provide a valid contact email using --email.'; return 2; }
  ((${#domains[@]} > 0)) || { st_error 'At least one --domain is required.'; return 2; }
  for domain in "${domains[@]}"; do
    [[ "$domain" =~ ^[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?$ && "$domain" != *..* ]] || { st_error "Invalid domain: $domain"; return 2; }
  done
  st_require_root
  st_info "Requesting a certificate for: ${domains[*]} using webroot $webroot"
  st_info 'Certbot will manage certificate files; private keys will not be printed or copied.'
  st_confirm 'Request/renew this certificate with the live ACME service?' || { st_info 'Cancelled.'; return 0; }
  local -a args=(certonly --webroot --webroot-path "$webroot" --agree-tos --non-interactive --email "$email")
  for domain in "${domains[@]}"; do args+=(-d "$domain"); done
  certbot "${args[@]}"
}
