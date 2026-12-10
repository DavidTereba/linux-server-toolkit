# Modules

Modules are planned, not yet implemented.

Each module must expose capability/dependency detection, a diagnostic mode, dry-run where applicable, explicit execution, and consistent exit codes and structured logs.

A module must clearly report when an optional service or application is absent. It must not infer that a service should be installed merely because its module exists.

Initial module families:
- backup: database, web, mail, system configuration and selected directories;
- ssl: certificate discovery, status and safe renewal helpers;
- cloud: encrypted snapshot transfer;
- mail: mailbox operations and spam tooling integrations;
- maintenance: updates, cleanup and service health;
- diagnostics: host inventory, resource usage and dependency reports.
