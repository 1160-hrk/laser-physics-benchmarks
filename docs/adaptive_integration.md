# Fresh-series integration checks

The adaptive fixture creates synthetic per-trial timing/validation records
through the actual integrated suite, adaptive search, JSON writers and ZIP
packager. The unmocked archive validator must independently recover all 25
metrics for the reference and 23 for the partial candidate. It checks
process, native and memory search selection and missing coverage.
The fixture is deliberately synthetic and must never initialize a real
ranking service or be treated as a hardware score.

The existing Linux TLS staging workflow additionally runs
scripts/staging_adaptive_tls_check.py. It starts a disposable loopback-only
Gunicorn HTTPS instance with a temporary self-signed certificate and fresh
SQLite database. The actual guided participant workflow is exercised with
fixture setup and measurement callbacks, but real local projection, HTTPS
preview/confirm, persistence, duplicate checks and snapshot rendering.
Checks include browser ranking/detail/comparison, wrong Host, untrusted
certificate, malformed archive, reserved reference, duplicate/replayed
ticket, service restart and retained registration. No private network,
production database or legacy result is involved.

This does not execute full real numerical workloads or automatic dependency
installation. Actual run time, full hardware coverage, reference calibration,
participant ZIP distribution and authorized network deployment remain open.
