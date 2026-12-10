# Contributing

Thanks for helping improve Linux Server Toolkit.

## Project status

The project is an early development release. Documented functionality should be treated as experimental until tested on clean Debian and Ubuntu virtual machines.

## Before opening a pull request

1. Keep modules optional and detect their dependencies before use.
2. Do not add host-specific paths, domains, usernames, IPs, email addresses or credentials.
3. Quote variables and handle filenames containing spaces/newlines safely.
4. Make destructive actions opt-in, previewable and recoverable where possible.
5. Add tests using temporary directories and mocks; never test against real system data.
6. Document supported distributions, dependencies, permissions and restore/recovery steps.
7. Run `bash -n`, `./tests/smoke.sh` and `python3 -m unittest discover -s tests -p 'test_*.py'`.
8. Run ShellCheck on every shell script.

## Style and security

- Bash scripts should start with `#!/usr/bin/env bash` and use `set -Eeuo pipefail` where compatible.
- Prefer small functions and clear exit codes.
- Print actionable errors to stderr.
- Do not silently ignore failures or silently install optional applications.
- Do not implement custom cryptography; use the documented libsodium primitives.
- Never commit secrets, logs, backups, Vault files, private keys, certificates or real server configuration.
