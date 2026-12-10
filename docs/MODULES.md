# Modules and command reference

All modules are optional except the core CLI. Each command checks the dependencies and paths it actually needs. Missing optional software produces an actionable error; the toolkit does not install it automatically.

## Core

- `server-tools help`
- `server-tools doctor`
- `server-tools system info`
- `server-tools system diagnostics`

## Backup

- `server-tools backup paths ABSOLUTE_PATH...`
- `server-tools backup web`
- `server-tools backup mail`
- `server-tools backup etc`
- `server-tools backup mysql`
- `server-tools backup verify FILE`
- `server-tools backup prune [DAYS] [--apply]`

Archives are created with restrictive permissions, tested for readability and accompanied by SHA-256 manifests. Backups are stored under `ST_BACKUP_ROOT` (default `/var/backups/server-tools`).

## Vault

- `server-tools vault init`
- `server-tools vault session [--timeout SECONDS]`
- `server-tools vault list|get|set|set-config|delete ...`
- `server-tools vault export FILE.vault`
- `server-tools vault import FILE.vault`

Requires libsodium. See [VAULT_DESIGN.md](VAULT_DESIGN.md).

## SSL

- `server-tools ssl status`
- `server-tools ssl renew --dry-run`
- `server-tools ssl renew --apply`
- `server-tools ssl issue --webroot PATH --email ADDRESS --domain DOMAIN [--domain DOMAIN ...]`

Certbot is optional. No private key is printed and Certbot-managed directories are never removed.

## Spam

- `server-tools spam learn [MAIL_ROOT]`

Requires `sa-learn`. The command does not delete or move messages.

## Cloud

- `server-tools cloud push-vault FILE.vault REMOTE:PATH`

Requires a configured rclone remote. Only encrypted Vault snapshots are accepted. Rclone configuration and its credentials are managed outside this toolkit.

## Maintenance

- `server-tools maintenance updates`
- `server-tools maintenance upgrade --apply`

Only regular apt upgrades are applied. No distribution upgrade or reboot is automatic.

## Additional helpers

- `server-tools network speedtest` — uses an already installed Ookla `speedtest` or `speedtest-cli`; does not install either.
- `server-tools session list|new NAME|attach NAME` — optional GNU Screen session helpers with validated session names.
- `server-tools ispconfig update` — runs the configured ISPConfig server script only after confirmation; `ST_ISPCONFIG_SERVER_SCRIPT` overrides the common default path.
- `server-tools security scan ABSOLUTE_PATH` — optional ClamAV recursive scan; creates a protected log and never moves/deletes infected files.
