# Changelog

## 0.2.0-dev

- Implemented the unified `server-tools` CLI and Debian/Ubuntu detection.
- Added verified filesystem, web, mail, `/etc` and MySQL/MariaDB backups.
- Added checksum verification and preview-first retention cleanup.
- Added Certbot status, webroot issuance and renewal commands.
- Added safe SpamAssassin learning without source-message deletion.
- Added encrypted SQLite Vault using libsodium Argon2id and XChaCha20-Poly1305.
- Added interactive Vault session with five-minute inactivity lock and encrypted snapshot import/export.
- Added rclone upload for encrypted Vault snapshots with remote checksum verification.
- Added system diagnostics, package-upgrade preview, install/uninstall scripts and CI tests.
- Explicitly excluded Helios, Instagram bot state, host-specific certificates and legacy credentials.

## 0.1.0-dev

- Initial safe CLI scaffold and architecture documentation.
