# Source archive review (sanitized summary)

The supplied legacy archive was reviewed as source material. Its original files, logs, cookies, checkpoints, account data and host-specific settings are deliberately **not included** in this repository.

## Items excluded from the public project

- The complete legacy Instagram bot directory, including cookie/session data, secret values, checkpoints, account lists and activity logs.
- macOS metadata (`.DS_Store`, `._*`) and historical runtime output.
- Legacy Speedtest CLI copy; it is unrelated to the core toolkit and has its own upstream licensing/version considerations.
- Host-specific certificate scripts and hard-coded domain names.
- Mail scripts containing a personal mailbox path or domain.
- Google Drive folder identifiers and server-specific remote configuration.
- Helios-specific scripts and paths (explicitly out of scope).
- Legacy MySQL scripts containing an embedded database password.

## Issues identified and addressed in the new design

- Database credentials embedded in shell scripts and passed on process command lines.
- Hard-coded backup paths and Google Drive folder IDs.
- Host-specific domains, mailbox addresses and service assumptions.
- `rm -rf` against dynamically constructed certificate paths.
- Spam-learning script that deleted source messages immediately after learning.
- Cleanup pipelines that could mishandle filenames and did not preview deletion safely.
- Backup pipelines without reliable failure propagation or integrity verification.
- Scripts that stopped web services without robust recovery on failure.
- Parsing `ls` output and unquoted variable expansion.
- Fixed assumptions about Apache, Nginx, ISPConfig, MySQL, Certbot, SpamAssassin and rclone/gdrive.

## Credential response

The source archive contained a literal MySQL password in multiple legacy scripts, plus Google Drive identifiers and bot session/secret material. Treat the exposed database password and any still-valid bot sessions/tokens as compromised: rotate/revoke them if they are still active. The sensitive literal values are intentionally not repeated here.

This report is a summary, not a guarantee that every possible secret in the original archive has been identified. Before publishing a release, scan the exact Git tree and release archive with a secret scanner (for example Gitleaks or TruffleHog), inspect the findings, and verify the archive contents independently.
