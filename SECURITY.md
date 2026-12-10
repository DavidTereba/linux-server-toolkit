# Security Policy

## Project status

Linux Server Toolkit is a development release. It performs real backup, maintenance and optional server operations; test on disposable systems and verify restores before using it on production servers. The Vault is implemented but has not had an independent security audit.

## Reporting a vulnerability

Please do not publish exploitable vulnerabilities, credentials or sensitive server details in a public issue. Until a private security contact is configured for this project, do not include secrets in GitHub issues; report only a high-level description and request a private contact channel.

## Security requirements

- Never commit passwords, API tokens, OAuth refresh tokens, cookies, private keys, production certificates, database dumps or production configuration.
- Never pass passwords as command-line arguments; process listings may expose them.
- Do not log secret values. Redact credentials and authorization headers. Do not expose Vault payloads, derived keys, passwords or decrypted values in diagnostics.
- Never pass Vault passwords or secret values as command-line arguments or environment variables.
- Keep sensitive settings in the encrypted Vault, not ordinary config files. Protect Vault storage with restrictive ownership and permissions (`root:root`, directory `0700`, files `0600`).
- Validate user-supplied paths and identifiers. Reject missing paths and unsafe targets; do not allow cleanup to operate outside the marked toolkit backup root.
- Use safe file iteration (`find -print0` with `read -r -d ''`) rather than parsing `ls` output.
- Destructive operations require explicit flags and interactive confirmation. Never silently delete messages, certificates, backups or application data.
- Use locks to prevent overlapping backups and Vault edits.
- Use temporary files with restrictive permissions; clean them up on failure.
- Verify backups and remote transfers. Return non-zero on any failure.
- Never claim a backup succeeded if a pipeline, archive validation or upload failed. Use `pipefail` where applicable.
- Do not print TLS private keys or include them in diagnostic output.
- Do not execute downloaded scripts directly from a network stream in production installation instructions; download, inspect and verify releases/checksums first.

## Vault-specific threat model

The Vault uses libsodium Argon2id and XChaCha20-Poly1305 to protect its encrypted SQLite payload and exported snapshots at rest. The interactive session holds decrypted values and a derived key in process memory and locks after inactivity. This does not protect against compromised root/kernel, memory inspection by a privileged process, keyloggers, or malware in a privileged unlocked session. Python cannot guarantee complete zeroization of all immutable memory copies. The database metadata required for decryption (format version, KDF parameters, salt and nonce) is visible; stored configuration and secrets are encrypted. See [docs/VAULT_DESIGN.md](docs/VAULT_DESIGN.md).

## Release checklist

- [ ] Secret scanning completed on the exact release tree and archive.
- [ ] No personal hostnames, email addresses, account identifiers or internal IPs in examples/tests.
- [ ] Shell syntax and static checks pass.
- [ ] Tests run in disposable Debian and Ubuntu VMs.
- [ ] Destructive commands tested in preview/dry-run mode.
- [ ] Backup restore tested from a generated test backup.
- [ ] Vault wrong-password and tamper tests pass; independent security review completed before stable release.
- [ ] Release archive inspected independently of the working tree.
