# Encrypted Vault — implementation design and behavior

## Operating model

The Vault is local-first. Each server has an independent encrypted SQLite Vault and works offline. A remote location stores immutable encrypted snapshot copies, not a live shared database. There is no automatic bidirectional merge.

## Cryptography and format

The current implementation uses libsodium through its stable C API:

- Argon2id13 for password-based key derivation.
- 16-byte random salt per Vault.
- 64 MiB memory and two Argon2id operations in the current format.
- XChaCha20-Poly1305 authenticated encryption.
- 24-byte fresh random nonce for each payload update.
- 32-byte derived encryption key.

The SQLite database contains one encrypted payload row and only the metadata needed to derive/decrypt it: format version, KDF name/parameters, salt, nonce and ciphertext. The encrypted JSON payload contains both `secrets` and `config`, so paths, email addresses, usernames and other configuration values are encrypted too.

The cryptographic implementation uses libsodium; no custom cipher or password hash is implemented. The format is versioned. Changing KDF parameters or encryption algorithms requires a migration path and test vectors.

## Session behavior

`server-tools vault session` unlocks the Vault in a foreground Python process. The derived key and decrypted payload remain in that process memory. The default inactivity timeout is 300 seconds; when no input is received for the configured timeout, the session exits and drops the key/payload references. `lock`, `exit`, EOF and terminal closure also end the session.

Python does not guarantee complete zeroization of immutable byte/string copies. The implementation overwrites a mutable copy of the derived key as a best-effort measure and clears the decrypted payload dictionary. The Vault does not claim protection against root, kernel, memory inspection, keyloggers or malicious code running as the unlocked administrator.

One-shot commands prompt for the password, perform one operation and exit. Passwords are never accepted as command-line arguments or stored in config files.

## File permissions

- Vault directory: `0700`.
- Vault database and encrypted snapshots: `0600`.
- Local state and lock directories: root-owned, `0700` when installed.
- The toolkit must not write decrypted payloads or plaintext exports to disk.

## Session commands

Inside `server-tools vault session`:

- `list` — list names and whether each is a secret or config value; never prints values.
- `set NAME` — prompt without echo and save a secret.
- `set-config NAME` — prompt without echo and save a configuration value (still encrypted).
- `get NAME` — reveal one requested value to the terminal.
- `delete NAME` — delete one value from the encrypted payload.
- `export FILE.vault` — copy an encrypted snapshot; it never exports plaintext.
- `lock` / `exit` — close the session.

One-shot `vault get|set|set-config|delete|list|export|import` commands prompt for the password on each invocation.

## Snapshot synchronization

A `.vault` file is a copy of the encrypted SQLite container. `server-tools cloud push-vault` accepts only `.vault` files, uses an explicitly configured rclone remote, and compares SHA-256 of local and downloaded remote ciphertext before reporting success. The toolkit does not delete remote copies or overwrite a snapshot in-place. The user manages retention at the storage provider.

The remote access credential must be available independently of the Vault snapshot. Do not store the only credential needed to retrieve the snapshot inside that same snapshot.

## Recovery and failure behavior

A wrong password, modified ciphertext, unsupported format, or failed authentication tag causes an error; no data is modified. Import verifies the candidate snapshot with the password and authentication tag before asking for confirmation and replacing the local Vault. Keep an offline copy. Losing the master password without a separately prepared recovery mechanism means the Vault cannot be decrypted.

## Current limitations

- One master password per local Vault; no per-user roles or multi-admin cryptographic identities.
- Session unlock is a foreground CLI session, not a system-wide background unlock service.
- Remote synchronization supports immutable snapshot upload; automatic conflict resolution and remote retention cleanup are not implemented.
- Secret retrieval prints the requested value to the invoking terminal/stdout. Callers must avoid logging or capturing it in unsafe places.
- The current SQLite payload is encrypted at the application layer, not by SQLCipher. Database metadata (format, salt, nonce and KDF parameters) remains visible, but stored values are encrypted.

These boundaries must remain explicit in user documentation.
