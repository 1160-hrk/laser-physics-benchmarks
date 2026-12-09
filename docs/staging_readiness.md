# Linux loopback staging readiness

Use the existing separately provisioned staging environment and a dedicated unprivileged Linux account. Configure the same absolute canonical DB, certificate and key paths, loopback host and port as the Gunicorn staging configuration. Use a private directory owned by that account (0700), private database/key files (0600), and no symlinks or shared hard links. The certificate can be readable but not writable by group/other. Ancestors must be owned by root or the service account and not writable by other users except sticky shared directories.

Run the helper under the same staging environment before starting the listener:

    "$UV_PROJECT_ENVIRONMENT/bin/python" scripts/check_staging.py

It checks Python and pinned dependency versions, loopback configuration, ownership/permissions, sidecars, minimum 256 MiB free disk space, key/certificate matching, certificate expiry greater than one hour and IPv4 loopback identity. The database check takes a bounded SQLite online snapshot into a temporary private directory, verifies the existing backup contract and managed state, then removes the temporary snapshot. It may interact with SQLite WAL/shm bookkeeping but does not change committed rows or restore over the live database. It is intended for administrator-controlled trusted directories, not arbitrary hostile files. The result contains only named pass/fail checks, no private paths or credentials. Exit 0 is readiness for this narrow local rehearsal, exit 2 indicates a failed check.

The certificate check does not establish client trust, full-chain validity or production certificate suitability. The helper does not start/stop a service, change permissions, generate persistent backups, open firewall ports or authorize deployment. Systemd lifecycle, retained backups, raw HTTP ingress limits and site-specific network configuration remain separate tasks.
