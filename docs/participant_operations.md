# Participant v3 pilot operations

The participant service has an isolated SQLite store. Back up that store
with the SQLite online backup API, not a raw copy of an active database.
Use the reviewed launcher/operations checkout with its locked environment:

    python scripts/backup_participant.py create --db LIVE_DB --directory PRIVATE_BACKUPS --series REVIEWED_SERIES_SHA256
    python scripts/backup_participant.py verify --directory GENERATION_DIRECTORY --series REVIEWED_SERIES_SHA256

The directory must already exist and be private. A successful generation
contains the database and a manifest, verified against the participant
ranking contract and SQLite integrity checks, then published by rename.
Do not restore over live state: verify a separate copy first. The helper
does not delete old generations, modify the service, or send alerts.
Monitor disk use and failed timer invocations; archive old generations
according to the laboratory retention policy. Store protected off-host
copies of the database backup, original reference and administrator seed,
public certificate, private TLS key and unit configuration separately.
A local backup is not disaster recovery. The database stores validated
projections, not the original uploaded archives.

Schedule the helper daily using a separate systemd oneshot/timer under
the service account, with absolute paths and the exact approved series.
Test a manual invocation and verify the generated snapshot before
enabling the timer. On WSL, systemd enablement does not keep the
distribution running; verify the Windows host hold/startup policy and
reboot recovery separately. Do not interrupt ongoing measurements or
other WSL work just to test a reboot.

The pilot network admits authorized subnet(s), not an individual
participant IP registration. No login is required; the service accepts
self-reported evidence, not authenticated machine identity. Keep the
configured distribution, certificate and live addresses out of public CI.
Use an approved internal distribution location. The existing Windows
and Apple Silicon ZIPs remain provisional until actual launcher
measurement/registration and operational acceptance have passed.
