# Participant ranking candidate

The twelve-metric participant pilot v3 uses a separate SQLite application
ID and default database path. Reuse the existing transactional preview,
confirmation, duplicate handling, alias checks and latest-accepted-run
policy. The participant inspector is the only input to this series.
Do not open legacy/adaptive databases as participant databases. A new
reference requires all twelve valid metrics, the explicit archive digest,
and the exact approved measurement commit and dependency lock. No
historical performance data or synthetic reference may initialize a
live series.

Each metric is normalized to reference = 1000 with larger indices
meaning faster. Four groups (six scientific core latencies, four native
latencies, process throughput, memory bandwidth) use geometric means of
all their metric indices. The provisional overall index is the equally
weighted geometric mean of the four group indices. This weighting is a
design choice for a simple default leaderboard, not a universal measure
of scientific usefulness; individual categories remain available.
A missing metric means no index for its group or overall, not a zero
score. Latest accepted run replaces the visible entry; never cherry-pick
the best metrics across submissions.

Admin-only staging commands:

    laserbench participant-rank --db NEW_DB init REFERENCE_ZIP --alias Reference --commit FULL_COMMIT --lock-sha256 LOCK --reference-sha256 DIGEST
    laserbench participant-rank --db NEW_DB board --output board.json

No live service, production reference, distribution or network settings
are changed in this stage. Next integrate the participant store with
the existing HTTPS preview/confirm and browser views, then the launcher.
V3 hardware calibration and review remain mandatory before initialization.

## Participant HTTPS service

Use the separate WSGI entry point laserbench.participant_wsgi:from_environment()
with absolute LASERBENCH_PARTICIPANT_DB and configured
LASERBENCH_PARTICIPANT_HOST. The single-process HTTPS ingress must be
configured as for the existing staging service. Routes /, /machine and
/compare are read-only; default ranking is overall, with category and
individual metric choices. /v2/board, /v2/preview and /v2/confirm reuse
bounded transport and explicit consent; the database contract prevents
legacy or full adaptive data from being served as participant results.
The pinned client must also check participant-ranking kind, commit,
lock, series digest and reference digest before submission. Snapshot
rendering supports both series. Machine guidance is derived from
validated participant projections, not the full adaptive advisor.
No new authentication or per-alias ownership is claimed for this
isolated candidate service. Limit it to the reviewed lab network.
No live service has been started; actual TLS and participant launcher
integration remain to be verified.

## Participant distribution

Administrator uses prepare_lab_config.py --participant to pin the short
series and the public certificate, then the existing platform-specific
build_lab_distribution.py with reviewed source and tools digests.
The package has Start LaserBench, View Rankings, and Register Saved
Results launchers. Start measures locally after START and opens the
local result HTML; registration requires a separate REGISTER response.
No server connection is required for the measurement itself (first-time
checkout and dependency provisioning may need Internet). Local replay
and pinned server identity are checked before upload. A failed or
skipped registration retains a local descriptor and raw archive; the
saved-result launcher selects it and retries without a new measurement.
No automatic upload. A confirmed duplicate is treated idempotently.
Existing legacy/adaptive configurations and launchers remain unchanged.
The short-series distribution has not yet been built with real tools or
verified on clean physical macOS/Windows computers. OS trust policies,
first-run provisioning time and actual lab-network acceptance remain
release gates. No private configuration or live reference is committed.

## End-to-end staging gate

scripts/staging_participant_tls_check.py uses the actual short-pilot
orchestration, raw archive packer/inspector, isolated SQLite database,
Gunicorn HTTPS transport, pinned client and launcher registration/retry
path. Only numerical timings and physical environment are synthetic.
Test offline measurement, preserved pending result, saved registration,
partial rank suppression, browser views, untrusted certificate/Host,
duplicate and ticket replay, and restart persistence. Run in the
existing Ranking TLS staging workflow. The local pipeline test also
mutates process evidence to reject an invalid reported numerical error.
Successful synthetic staging is not proof of runtime, physical accuracy,
clean-machine setup or lab network availability.

## Local delivery timing

The participant launcher reports pinned checkout/environment setup separately
from elapsed measurement-to-local-report-open attempt. The latter includes
the measurement subprocess, archive preparation, pending descriptor and
browser-open call, but not initial distribution bootstrap before the Python
launcher, registration, or network transfer. A browser-open attempt does
not prove the browser rendered the page. The local launcher-timing.json
records both elapsed times and the provisional 600-second target check.
No timing sidecar is uploaded. The actual distribution/bootstrap and
clean-machine wall time must still be measured in acceptance testing.

If execution or archive preparation fails after a local HTML report was
created, open that report and retain the raw evidence; no submission or
registration is attempted. A successfully prepared archive gets its
pending descriptor before the browser is opened, so declining registration
or an unavailable browser does not require remeasurement.

## Private reference preparation

The reviewed seed package contains the exact selected original submission
archives (reference.zip and windows-candidate.zip) and seed.json. Keep
the package, reference digest and seed digest in private administrator
storage. Do not attach them to public issues, CI or repository files.
Use the measurement commit and lock pinned in the physical calibration
review, and the independently recorded seed digest:

    uv run --locked --python 3.12 python scripts/prepare_participant_seed.py PRIVATE_SEED_ZIP --sha256 TRUSTED_SEED_SHA256 --commit APPROVED_MEASUREMENT_COMMIT --lock-sha256 APPROVED_LOCK --output-dir NEW_PRIVATE_STATE_DIRECTORY

The parent directory must already be private (restrict ACLs on Windows);
the output directory must not exist. The script independently replays both
original archives before creating any output. It initializes only the
reference in a fresh participant.sqlite3, saves original submission bytes,
and writes a read-only candidate comparison and reference-only board.
It does not register the Windows result, start a service, or change
network settings. If a later write fails, inspect the incomplete new
directory and choose a different unused output path; never overwrite an
existing store. The candidate is eligible for explicit registration after
consent and actual service acceptance, not automatically imported.
Use the same separate participant database for the pilot only after
reviewing the generated evidence; a staging service uses a disposable
copy or a separately initialized directory. The legacy ranking service
and database are not inputs to this process.

## Canonical ingress and isolated backend

The participant-specific Gunicorn configuration binds only to IPv4 loopback
at LASERBENCH_PARTICIPANT_BACKEND_PORT. LASERBENCH_PARTICIPANT_HOST is
the exact approved canonical IPv4 address and port, independently of the
backend port. LASERBENCH_PARTICIPANT_CERT and LASERBENCH_PARTICIPANT_KEY
must be absolute paths; the key must not be group/world accessible.
The certificate must include the canonical address in its subjectAltName.
Use the participant WSGI entry point, separate state, non-root identity and
reviewed server environment. No existing service or port mapping is altered.
The TLS staging test exercises the canonical Host and certificate with
a local curl connection override, not an externally reachable listener.

A Windows portproxy can hide the original peer address from WSL; client-side
source-network checks are not server-side authorization. Before forwarding,
review the actual Windows firewall profiles, effective inbound rules, explicit
authorized source networks, interface/address ownership and institutional
network policy. Do not expose this anonymous write API to the Internet or
assume a globally routed campus address is private. Keep the backend local
until the ingress restrictions and both allowed and denied client probes
are verified. Do not disable TLS verification, replace the legacy rule,
or create a broad allow rule. Service startup, host reboot/lifecycle,
backups and physical distribution acceptance remain separate gates.
