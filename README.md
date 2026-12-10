# Linux Server Toolkit

A modular, safety-first administration toolkit for Debian and Ubuntu servers. It provides both a command-line interface for automation and an optional interactive Textual application for day-to-day server administration.

**Current version:** `0.2.0-dev`
**Status:** usable development release. Test on a disposable VM and verify restore procedures before using it on production systems.

## What it does today

- Detects Debian/Ubuntu and checks core/optional dependencies without assuming that MySQL, a mail server, Certbot, SpamAssassin, rclone or systemd exists.
- Collects basic host diagnostics.
- Creates verified, permission-restricted `.tar.gz` backups of explicit paths and the detected web, mail or `/etc` presets.
- Creates verified all-database MySQL/MariaDB dumps using local socket authentication by default, with optional password retrieval from the encrypted Vault.
- Lists Certbot certificates and runs renewal simulations; live renewal requires an explicit flag and confirmation.
- Learns from existing SpamAssassin Junk/Spam Maildir folders without deleting or moving source messages.
- Previews backup retention cleanup; deletion requires `--apply` and interactive confirmation.
- Uploads encrypted `.vault` snapshots through an explicitly configured rclone remote and verifies the remote checksum.
- Provides an encrypted local Vault for secrets and configuration, with an interactive session and inactivity auto-lock.
- Shows package upgrades before applying regular upgrades; it never runs `dist-upgrade` or reboots automatically.
- Provides optional network speed test, GNU Screen session helpers, configured ISPConfig server refresh and ClamAV scanning without automatic quarantine.

## Supported systems

Initial supported family: Debian and Ubuntu releases with `apt`/`dpkg`. Core diagnostics can degrade gracefully if systemd is absent. Each optional module checks its own commands and paths. Unsupported distributions are rejected by the installer rather than assumed to work.

## Install

```bash
git clone https://github.com/DavidTereba/linux-server-toolkit.git
cd linux-server-toolkit
sudo ./install.sh
server-tools doctor
```

The installer requires Bash, Python 3 and standard archive utilities. Vault encryption additionally requires `libsodium23`:

```bash
sudo apt-get update
sudo apt-get install libsodium23
```

Optional modules need optional software only when used:

| Feature | Optional package / command |
|---|---|
| MySQL/MariaDB backup | `mariadb-client` or `default-mysql-client` |
| SSL status/renewal | `certbot` |
| Spam learning | `spamassassin` (`sa-learn`) |
| Encrypted snapshot transfer | `rclone` |

The toolkit does not silently install optional applications.

## Quick start

```bash
server-tools help
server-tools doctor
server-tools system info
server-tools system diagnostics
```

## Interactive terminal UI

The native Textual administration interface is an optional dependency, installed into an isolated virtual environment so it does not modify the operating system's Python packages.

From the project checkout, install the toolkit and the UI:

```bash
sudo ./install.sh
sudo bash ./install-ui.sh
sudo server-tools ui
```

The interface provides a live dashboard, clickable navigation, native dialogs, forms, data tables and background task output. Its progress bar is indeterminate when an underlying command does not report a measurable percentage; it does not fabricate progress. Vault unlock, creation, item management, authenticated snapshot import and encrypted snapshot export use the Vault Python API directly; the master password is entered in masked UI fields. The Vault auto-locks after the configured inactivity timeout. Backup, SSL, maintenance, security, spam and optional operations use the existing module entry points, while the UI handles navigation and required confirmations without exposing a shell prompt. Operations remain inside the application.

The regular `server-tools` CLI remains available for scripts and automation. If you only install the base toolkit, the CLI continues to work; install the optional UI separately when needed.

## Backups

Backups are stored under `/var/backups/server-tools` by default. Override with `ST_BACKUP_ROOT` in `/etc/server-tools/config.conf`. The directory and backup files are created with restrictive permissions. Web, mail and `/etc` archives can contain sensitive data; they are local plaintext archives in this development version. Keep the backup filesystem protected and encrypt it separately before copying it off-server. Only the Vault snapshot transfer command is currently allowed to send data to rclone.

```bash
# Back up one or more explicit absolute paths
sudo server-tools backup paths /var/www /etc/nginx

# Convenience presets; each preset discovers existing locations
sudo server-tools backup web
sudo server-tools backup mail
sudo server-tools backup etc

# Dump all databases (socket authentication by default)
sudo server-tools backup mysql

# Verify an archive and its SHA-256 manifest
sudo server-tools backup verify /var/backups/server-tools/files/DATE/paths-DATE.tar.gz

# Preview retention cleanup (default: 30 days)
sudo server-tools backup prune 30

# Delete only after explicit apply flag and interactive confirmation
sudo server-tools backup prune 30 --apply
```

A missing optional preset path is reported instead of generating an empty archive. Explicitly requested missing paths are errors. Backups are serialized with a lock to prevent overlapping MySQL dump runs.

### MySQL/MariaDB credentials

Local socket authentication is preferred. Do not put database passwords in shell scripts, command arguments or the plain config file. To use a Vault password, initialize the Vault, add `mysql.password`, then set this non-secret option in `/etc/server-tools/config.conf`:

```bash
ST_MYSQL_USE_VAULT=1
ST_MYSQL_USER=root
ST_MYSQL_HOST=localhost
```

The password is placed only in a temporary mode-0600 MySQL option file, which is removed after the dump. Avoid exporting the password in the environment.

### Restore guidance

For a filesystem archive, inspect it first:

```bash
tar -tzf backup.tar.gz | less
```

Restore only to a verified destination, ideally in a test VM:

```bash
sudo tar -xzpf backup.tar.gz -C /
```

For a MySQL/MariaDB dump:

```bash
gzip -t mysql-all-DATE.sql.gz
gzip -dc mysql-all-DATE.sql.gz | sudo mariadb
# or: gzip -dc mysql-all-DATE.sql.gz | sudo mysql
```

A database restore can overwrite live data. Confirm the target and take a separate pre-restore backup first. The toolkit deliberately does not automate destructive restores in this development release.

## Encrypted Vault

The Vault stores the complete logical payload—including passwords, API keys, usernames, paths, hostnames and email addresses—as one authenticated encrypted payload in SQLite. Metadata required for decryption (format version, KDF parameters, salt and nonce) is outside the ciphertext; values are not.

- Password-based key derivation: Argon2id via libsodium.
- Authenticated encryption: XChaCha20-Poly1305 via libsodium.
- Vault directory mode: `0700`; database and snapshots mode: `0600`.
- Master password is never stored or accepted as a command-line argument.
- No privileged unlock daemon is kept running.
- An interactive session holds the key in process memory and auto-locks after five minutes of inactivity by default.
- Snapshots are encrypted SQLite files; remote sync transfers ciphertext only.

```bash
# Initialize once
sudo server-tools vault init

# Start an interactive Vault session (auto-lock default: 300 seconds)
sudo server-tools vault session

# Session commands:
# list
# set mysql.password        (secret value is entered without echo)
# set-config mail.root      (also encrypted)
# get mysql.password
# delete mysql.password
# export /root/server-vault-backup.vault
# lock
```

One-shot operations are also available (`vault set`, `vault get`, `vault list`, `vault export`, `vault import`) and prompt for the password each time. Do not put the password in command arguments, environment variables, terminal history or automation logs.

### Encrypted snapshot sync

Configure rclone independently using its own protected configuration. The rclone remote must be available to the same account that runs the command. The toolkit only uploads `.vault` files through this command:

```bash
sudo server-tools vault export /root/server-vault-backup.vault
sudo server-tools cloud push-vault /root/server-vault-backup.vault remote:server-tools/host-a
```

The remote object is verified against the local SHA-256 checksum. Snapshots are immutable from the toolkit's perspective; it does not delete remote copies or merge multiple Vaults. Keep at least one offline recovery copy. The rclone credentials needed to retrieve a snapshot must be recoverable independently of that snapshot.

To restore, download the `.vault` file with rclone, then:

```bash
sudo server-tools vault import /root/recovered.vault
```

The import verifies the password and authentication tag before asking for confirmation and replacing the local Vault. Losing both the master password and any separate recovery material makes the data unrecoverable.

**Threat boundary:** this protects data at rest from ordinary filesystem readers. It does not protect against a compromised root account, kernel, keylogger, or malicious process running as the administrator while the Vault is unlocked. Python cannot guarantee perfect zeroization of all immutable copies in memory.

## SSL / Certbot

```bash
sudo server-tools ssl status
sudo server-tools ssl renew --dry-run
sudo server-tools ssl renew --apply
sudo server-tools ssl issue --webroot /var/www/example/web --email admin@example.com --domain example.com --domain www.example.com
```

Live renewal requires explicit `--apply` and confirmation. `ssl issue` uses Certbot webroot mode and requires an explicit webroot, contact email and one or more domains. The toolkit does not stop Apache/Nginx by default, print private keys, or delete Certbot-managed certificate directories. Use Certbot's own renewal hooks for site-specific deployment actions.

## SpamAssassin

```bash
sudo server-tools spam learn /var/vmail
```

The command discovers known `.Junk/cur`, `.Spam/cur` and `Junk/cur` folders, previews the approximate message count, asks for confirmation, and learns from them. It does not delete or move source messages.

## Additional legacy helpers

```bash
server-tools network speedtest
server-tools session list
server-tools session new maintenance
server-tools session attach maintenance
sudo server-tools ispconfig update
sudo server-tools security scan /var/www
```

These are optional and detect their dependencies. ISPConfig uses `ST_ISPCONFIG_SERVER_SCRIPT` if its update script is installed outside the common path. ClamAV scanning never moves or deletes files automatically; infected results require manual review. Network speed testing may contact a third-party speed-test service.

## Maintenance

```bash
sudo server-tools maintenance updates
sudo server-tools maintenance upgrade --apply
```

The first command refreshes apt metadata and simulates available upgrades. The second shows a simulation, requires `--apply` and confirmation, and performs regular upgrades only. No `dist-upgrade`, automatic reboot or unattended service restart is performed.

## Configuration and state paths

| Path | Purpose |
|---|---|
| `/etc/server-tools/config.conf` | Non-secret settings; mode `0600` |
| `/var/lib/server-tools/vault/` | Local encrypted Vault; mode `0700` |
| `/var/lib/server-tools/locks/` | Operation locks |
| `/var/log/server-tools/` | Reserved for future structured logs |
| `/var/backups/server-tools/` | Local backup archives |
| `/opt/linux-server-toolkit/` | Installed program files |

Sensitive settings belong in the Vault, not `config.conf`.

## Publish the source tree to the connected GitHub repository

The project includes `scripts/publish-to-github.sh` for publishing from a machine that has GitHub authentication configured in Git. It clones the existing repository, copies this source tree, runs the smoke/unit tests and a high-confidence secret-file/pattern check, then commits and pushes to `main`.

```bash
# On a machine with Git and an authenticated GitHub credential helper:
git config --global user.name "Your GitHub display name"
git config --global user.email "Your GitHub noreply email"
./scripts/publish-to-github.sh
```

The script does not contain or request a personal access token. It uses the Git credentials already configured on that machine and refuses to publish common secret/key/Vault/backup file types.

## Uninstall

```bash
sudo ./uninstall.sh
```

Uninstall removes toolkit program files only. It preserves configuration, Vault, logs, state and backups. Review and remove those separately only if you are certain they are no longer needed.

## Development and tests

```bash
bash -n install.sh uninstall.sh bin/server-tools lib/*.sh modules/*.sh tests/*.sh
./tests/smoke.sh
python3 -m unittest discover -s tests -p 'test_*.py'
```

Run tests in clean Debian and Ubuntu virtual machines. Do not test destructive operations against production data.

## Legacy archive migration

The original scripts are not copied into the repository. Their useful workflows have been rewritten as modules. The archive contained an embedded database password, Google Drive folder identifiers and bot session data. Rotate any credentials or sessions that may still be active. See [the sanitized source audit](docs/ORIGINAL_SCRIPTS_AUDIT.md).

## License

MIT. See [LICENSE](LICENSE).
