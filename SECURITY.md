# Security Policy

## Status

Linux Server Toolkit is in early development and is not production-ready. Do not rely on it to protect production systems or secrets until the relevant components have been implemented, reviewed and tested.

## Reporting a vulnerability

Please do not publish exploitable details in a public issue. Contact the repository maintainer privately through GitHub's available security reporting mechanism.

## Security requirements

- Never commit credentials, private keys, cookies, tokens, personal server configuration or real backup data.
- Never put secrets in command-line arguments, logs, debug output or crash reports.
- Use maintained cryptographic libraries; do not design custom cryptography.
- Use authenticated encryption and unique nonces.
- Apply restrictive filesystem permissions to Vault, backups and configuration.
- Fail closed on authentication, integrity, permission and dependency errors.
- Make destructive operations explicit, previewable and recoverable where possible.
- Treat root compromise and malware running as the same administrator as outside the Vault's protection boundary.
- Encrypted backups must be verified and restore-tested.

## Secret handling

If a secret is accidentally committed, remove it from the repository and rotate/revoke it immediately. Deleting the visible file alone does not remove it from Git history or existing clones.
