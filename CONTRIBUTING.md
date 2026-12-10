# Contributing

Thanks for your interest in Linux Server Toolkit.

## Current state

The project is an early scaffold. The documented features are plans, not claims of complete functionality.

## Development principles

- Target supported Ubuntu and Debian releases; document the tested versions.
- Detect optional commands and services before use.
- Do not silently install dependencies or change host configuration.
- Prefer small, independent modules with a shared safe core.
- Provide dry-run and explicit confirmation for destructive actions.
- Use shellcheck and shell syntax checks for shell scripts.
- Add tests for missing dependencies, permission errors, absent services and unsafe paths.
- Do not include real credentials, logs, IP addresses, domains, email addresses or server-specific configuration in tests or examples.

## Pull requests

Explain the use case, affected distributions, dependencies, risk of data loss and test coverage. Never submit production secrets or real server data.
