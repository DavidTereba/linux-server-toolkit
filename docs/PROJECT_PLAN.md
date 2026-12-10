# Project plan and implementation status

## Product direction

Linux Server Toolkit consolidates the useful tasks from older one-off server scripts into one reusable administrator command. It targets Debian and Ubuntu and must handle optional applications being absent without crashing or making assumptions.

Helios and all Helios-specific logic are excluded.

## Legacy workflows mapped into modules

| Legacy workflow | New implementation |
|---|---|
| `zaloha_mysql`, `new/3_zaloha_mysql`, `new/database_backup_new.sh` | `backup mysql` — MySQL/MariaDB all-database dump, no embedded password, integrity check |
| `zaloha_maily`, `new/2_zaloha_maily`, `new/mail_backup.sh` | `backup mail` — discover existing mail roots; archive with verification |
| `zaloha_www`, `new/www_backup.sh` | `backup web` — discover common web roots; archive with verification |
| `zaloha_etc` | `backup etc` — archive `/etc` with verification |
| `clean_mysqlback` | `backup prune` — preview first; explicit apply and confirmation |
| `letsencrypt-*`, `renew-letsencrypt.sh`, `renew_certs_nginx` | `ssl status`, `ssl renew --dry-run`, `ssl renew --apply`; no direct Certbot file deletion or default web-service stop |
| `learnspam` | `spam learn` — learn from discovered Junk/Spam Maildirs without deleting messages |
| `spam-move.sh` | Not copied as-is; old exit-code and filename handling was unsafe. A future quarantine command needs a dry-run, message-level validation and reversible move semantics |
| `gdrive`, `connect_GDrive`, `gdrivetest.sh` | `cloud push-vault` using optional rclone; no embedded Drive folder IDs; only encrypted `.vault` snapshots are accepted |
| `scan.sh` | `security scan PATH` — optional ClamAV scan of an explicit path, no automatic quarantine or deletion |
| `serverreload` | `ispconfig update` — optional configured script, explicit confirmation and executable/path check |
| `upgrade` | `maintenance updates` and `maintenance upgrade --apply` — regular upgrades only, no dist-upgrade |
| `namescreen` | `session list|new|attach` — GNU Screen helper with validated names |
| `speedtest` | `network speedtest` — optional installed Ookla/speedtest-cli client |

## Implemented in 0.2.0-dev

- Debian/Ubuntu detection and core/optional dependency checks.
- System information and diagnostics.
- Generic path, web-root, mail-root and `/etc` backups.
- MySQL/MariaDB all-database dump with socket auth by default and optional Vault password lookup.
- Archive validation and SHA-256 manifest generation.
- Retention preview with explicit destructive apply and confirmation.
- Certbot certificate issuance using webroot, status and renewal dry-run/live mode.
- SpamAssassin learning from discovered folders without deleting source messages.
- Encrypted Vault with Argon2id and XChaCha20-Poly1305 through libsodium.
- Foreground Vault session with five-minute inactivity lock.
- Encrypted `.vault` snapshot export/import and rclone upload with checksum verification.
- Safe install/uninstall behavior that preserves user data.

## Next implementation stages

1. Add automated integration tests on clean Debian and Ubuntu VMs, including optional applications missing.
2. Add database selection, per-database dump/restore tests, and restore automation restricted to explicit targets.
3. Add configurable backup retention policy and local encrypted archive support.
4. Add safe mail quarantine workflow and optional ClamAV diagnostics.
5. Add scheduled backup support via systemd timers only when systemd exists; otherwise document cron integration.
6. Review Vault cryptography, session process behavior and backup recovery with an independent security review before a stable release.

## Release gates

A module is stable only after tests cover success, missing dependencies, insufficient permissions, low disk space, interrupted execution, malformed config, path traversal, partial failure and recovery/restore. Test on clean Debian and Ubuntu VMs before tagging a release.
