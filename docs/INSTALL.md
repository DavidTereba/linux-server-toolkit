# Installation and removal

## Requirements

- Debian or Ubuntu.
- Bash, Python 3, tar, gzip, coreutils and util-linux (`flock`).
- `libsodium23` for the encrypted Vault.
- Optional packages are checked only when the related module is used: `mariadb-client` / `default-mysql-client`, `certbot`, `spamassassin`, `rclone`.

## Install from source checkout

```bash
git clone https://github.com/DavidTereba/linux-server-toolkit.git
cd linux-server-toolkit
sudo ./install.sh
server-tools doctor
```

The installer checks OS and core prerequisites. It installs program files under `/opt/linux-server-toolkit`, the command symlink under `/usr/local/bin`, non-secret config under `/etc/server-tools`, and runtime directories under `/var/lib/server-tools` and `/var/log/server-tools`. Existing config is preserved. No optional server package is silently installed.

## Configure

Edit `/etc/server-tools/config.conf` with non-secret options only. Keep it mode `0600`. Passwords, tokens, private keys, mailbox identities and other sensitive values belong in the Vault.

## Uninstall

```bash
sudo ./uninstall.sh
```

The uninstaller removes toolkit program files and its symlink only when the symlink points to this installation. It preserves `/etc/server-tools`, `/var/lib/server-tools`, `/var/log/server-tools` and `/var/backups/server-tools`.
