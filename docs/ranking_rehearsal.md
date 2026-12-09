# Rehearse the ranking system with existing measurements

Run the [local bundle preflight](ranking_preflight.md) before the rehearsal to check recorded Git/lock provenance and current intake without a server.

Use the disposable rehearsal to exercise the actual ranking intake, authenticated loopback API, transactional ownership checks, history, deletion, SQLite backup and restore. It does not rerun workloads or deploy a service. Run from a reviewed checkout with the locked environment:

    uv run --locked --python 3.12 python scripts/rehearse_ranking.py --reference PATH_TO_REFERENCE_ZIP --reference-sha256 FULL_REFERENCE_SHA256 --candidate PATH_TO_CANDIDATE_ZIP --candidate-sha256 FULL_CANDIDATE_SHA256

Use actual locally computed SHA-256 digests from trusted source files. Both inputs must be distinct, compatible, completed Standard bundles. This rehearsal uses exact recorded commit and lock matching; it does not approve cross-commit compatibility or freeze a reference for release. The reference is only a temporary normalization for the test.

For older calibration wrappers containing the original Standard files and the specifically named extended-NL02-r2.json and/or endurance-monitor-v2.json diagnostics, explicitly add --allow-diagnostic-wrapper. All other unexpected members remain rejected. The conversion copies only the exact manifest and its listed files, checking their original hashes, without modifying source ZIPs, recalculating timings or altering the manifest. It records both the original archive digest and the derived archive digest, and lists omitted diagnostic names. The derived archive is used only for this rehearsal, not automatically published or adopted as an official reference. Original diagnostic contents are not evaluated.

The script uses a fresh temporary directory, temporary credentials and an ephemeral IPv4 loopback listener. It compares the preview and recorded ranking with the offline computation, confirms that preview does not write, tests unauthorized submission, confirmation, history access and deletion, rejects confirmation replay, backs up and restores the database, checks restored ranking and ownership, and verifies deletion isolation and revoked credential rejection. The temporary listener and directory are cleaned up on normal completion and ordinary exceptions. No live database, participant credentials or real network deployment are touched.

The final JSON contains provisional indices, original and derivative digests, measurement provenance and the checks actually completed. Do not publish it without reviewing what the lab permits sharing. A failure exits nonzero; it does not imply that the original scientific calculation is invalid. CI exercises the same path using synthetic measurements only. A real-bundle rehearsal is a separate local check; TLS, actual browser and production deployment remain unverified.
