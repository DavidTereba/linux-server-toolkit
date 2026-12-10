# Linux Server Toolkit

Universal, modular Linux server administration toolkit for Ubuntu and Debian.

> **Status: early development scaffold — not production-ready.** Do not run on production servers yet.

## Goals

- Work across supported Ubuntu and Debian systems without assuming optional services are installed.
- Detect missing dependencies and explain safe installation options.
- Provide modular backup, database, mail, web, SSL, cloud storage, maintenance, spam and diagnostics tools.
- Guard destructive operations, support dry-run, log outcomes and verify backups.
- Never embed credentials in scripts or leak them through logs or process arguments.

## Secure Vault — selected architecture

Each server has its own local encrypted Vault and remains fully usable offline. Encrypted snapshots can be synchronized to remote storage. Only encrypted snapshot files leave the server; no central service or plaintext secret synchronization is required.

The Vault is unlocked for an interactive administrator session and automatically locks after inactivity (target default: five minutes). The master password is never stored. Modules access values through a shared Vault interface and must not read or handle key material directly. Non-interactive automation must use an explicitly designed, limited mechanism; it must not silently keep the interactive Vault unlocked.

The design targets Argon2id for password-based key derivation and XChaCha20-Poly1305 for authenticated encryption, using maintained cryptographic libraries. The database format and implementation are not yet complete. Cryptography must not be implemented from scratch. Root compromise is outside the Vault's protection boundary.

## Safety principles

- Detect OS, versions, package manager, privileges, tools, services, paths and free disk space before acting.
- Do not silently install packages or alter server configuration.
- Require explicit confirmation for destructive actions; provide dry-run wherever practical.
- Treat missing dependencies and unsupported configurations as clear, safe errors.
- Never log secret values or put passwords in command-line arguments.
- Verify archive existence, integrity and upload completion before reporting backup success.
- Keep configuration and runtime data outside the source checkout, with restrictive permissions.
- Helios-specific functionality is intentionally excluded.

## Planned modules

- Backup: MySQL/MariaDB, websites, mail, system configuration and selected directories.
- SSL: certificate discovery, status, renewal and safe deploy/reload hooks.
- Cloud storage: encrypted backup transfer via supported tools such as rclone.
- Mail and spam tools: optional integration with installed mail stack components.
- Maintenance: package updates, cleanup and service checks, always with previews and safeguards.
- Diagnostics: CPU, memory, disk, network, services and dependency reports.

Modules must gracefully handle absent applications such as MySQL, Postfix, Dovecot, Apache, Nginx, ISPConfig, Certbot and rclone.

## Development

This repository currently contains the initial project definition. Vault, backup and server-management features are specifications only until implemented and tested. Use disposable virtual machines for development and testing. Never test destructive operations against important data.

## License

MIT. See [LICENSE](LICENSE).
