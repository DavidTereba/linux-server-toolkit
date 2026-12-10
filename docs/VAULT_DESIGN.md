# Secure Vault Design

## Chosen operating model

The Vault is local-first and hybrid:

- Each server has its own independent local Vault.
- The server can unlock, read and update its Vault without network access.
- Optional synchronization transfers encrypted snapshot files to remote storage.
- No remote service needs the plaintext configuration or master password.
- A snapshot can be restored to another server by an administrator who knows the Vault unlock credential.

## Session lifecycle

- Unlock for the lifetime of an interactive administrator session.
- Default inactivity timeout target: five minutes, configurable.
- Lock on explicit request, session exit, terminal hangup and detected idle timeout.
- Clear in-memory key material on lock as far as the implementation/runtime permits.
- Do not leave a privileged daemon holding decrypted secrets.
- Non-interactive jobs need a separate, explicitly designed credential mechanism. Never weaken the interactive model by persisting the master password.

## Cryptographic design requirements

- Password-based key derivation: Argon2id with a unique random salt and documented parameters.
- Authenticated encryption: XChaCha20-Poly1305 (or another explicitly reviewed AEAD construction if platform constraints require it).
- Nonce uniqueness for every encryption under a given key.
- Versioned envelope format with algorithm identifiers and KDF parameters.
- Constant-time authentication checks provided by a reputable library.
- Key rotation and migration support.
- No custom cryptographic primitives or home-grown password hashing.

## Database

The first implementation should use a small local database. Evaluate SQLCipher versus encrypted records in SQLite before committing to a storage format.

Requirements:
- No plaintext secrets in database pages, journal/WAL files, temporary files or crash dumps.
- Encrypt sensitive values and, where practical, metadata that can reveal account names, hostnames, paths or email addresses.
- Strict file permissions and safe ownership.
- Atomic writes and crash recovery.
- Schema versioning and migration tests.
- Integrity validation before import and after restore.

## Snapshot synchronization

- Export a self-contained encrypted snapshot.
- Synchronize only ciphertext.
- Include format version, vault identifier, snapshot identifier, creation timestamp and integrity/authentication metadata in the envelope.
- Never upload plaintext exports or key material.
- Detect stale snapshots and concurrent updates; do not silently overwrite a newer snapshot.
- Keep multiple versions and support explicit restore selection.
- Verify remote upload by size/hash and authenticated decryption test after download.
- Support offline operation and later synchronization.
- Remote object names should not expose secrets or personally identifying metadata.

## Access control and threat model

The Vault protects stored data at rest against ordinary filesystem readers and protects editing behind an unlock credential. It does not protect against:
- a compromised root account,
- malicious code running as the unlocked administrator,
- memory inspection by a sufficiently privileged process,
- keyloggers or compromised terminal sessions.

Use OS permissions, least privilege and process isolation to reduce exposure. Be explicit about this boundary in user-facing documentation.

## Module interface

Modules request named values through a shared Vault client/interface. Modules must not:
- read the encrypted database directly,
- receive the master password,
- log returned secrets,
- place secrets in command-line arguments,
- persist decrypted values to world-readable files.

Prefer passing secrets through protected file descriptors, stdin pipes or short-lived mode-0600 files only where the consuming tool requires it. Clean up temporary material on every exit path.

## Recovery

A user who loses the master password must not be promised a password reset that decrypts the Vault. Recovery depends on a separate recovery key or a previously exported recoverable credential, designed and documented before release. Losing both the password and recovery material means the Vault data is unrecoverable.

## Implementation status

This document is a design specification. No production-grade Vault implementation is included yet.
