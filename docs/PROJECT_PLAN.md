# Project Plan

## Product direction

Linux Server Toolkit is a portable, modular administration toolkit for Ubuntu and Debian servers. It should make common maintenance and backup tasks consistent across different VPS and dedicated servers.

## Core requirements

1. Detect distribution, version, architecture, package manager, init system and available utilities.
2. Check permissions and capabilities before any operation.
3. Detect optional applications and services; skip or explain unavailable modules safely.
4. Keep configuration and runtime data outside the repository.
5. Provide consistent logging, exit codes, dry-run, confirmation and error handling.
6. Verify all backups and transfers before reporting success.
7. Keep modules independently callable from CLI and automation.

## Planned modules

- Vault and configuration management.
- MySQL/MariaDB backup and restore.
- Website and filesystem backup.
- Mailbox and mail-server backup/integration.
- SSL certificate discovery and renewal helpers.
- Encrypted remote backup transfer.
- Spam/mail maintenance integrations when supported applications exist.
- System maintenance and diagnostics.

Helios-specific functionality is out of scope.

## Implementation stages

### Stage 1 — Core

OS detection, dependency checks, permissions, path validation, logging, CLI dispatcher and test harness.

### Stage 2 — Vault

Local encrypted database, unlock/lock session lifecycle, key derivation, encryption interface, access-control model, encrypted snapshot export/import and restore tests.

### Stage 3 — Backups

Database, web, mail and system configuration backup with integrity verification, retention policies and restore procedures.

### Stage 4 — Integrations

Remote encrypted snapshot synchronization, SSL, mail/spam and maintenance modules.

### Stage 5 — Quality

Test matrix across clean Ubuntu and Debian VMs, ShellCheck, CI, threat review, documentation and release packaging.

## Release gate

No module is production-ready until tests cover successful use, missing dependencies, insufficient permissions, insufficient disk space, interrupted execution, malformed config, path traversal and recovery/restore.
