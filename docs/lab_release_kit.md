# Stage 92: private participant release kit

## Keep the standard workflow first

The existing Participant v4 package is the standard test (12 metrics,
approximately 600 seconds after setup). Start LaserBench opens the local
report; REGISTER is separate and optional. View Rankings and Register
Saved Results must not run a benchmark. The ranking series, reference,
launcher, HTTPS configuration and recorded measurement commit are not
changed by this stage.

The optional diagnostic package is separate (Focused/Full, 900/3600
second target budgets, unranked and local-only). Its report includes the
Stage 91 exact-workload explorer. Do not run both tests simultaneously.
A combined package is optional, not a migration requirement. Existing
accepted Participant v4 packages may continue to be distributed alone.
A multi-machine Advisor HTML is a separate, read-only local report;
share it only after reviewing its machine aliases and measurement
metadata. It is not a participant submission or live ranking.

## Private assembly

Use the already reviewed platform-specific Participant v4 ZIP and a
reviewed diagnostic candidate for the same platform. Record their exact
SHA-256 hashes from independent trusted records, not from the input files
alone. Do not rebuild or replace the live participant reference merely
to update diagnostics.

From a reviewed analysis checkout, execute locally as the administrator:

    uv run --locked --python 3.12 python scripts/build_lab_release_kit.py --target windows-x64 --participant-zip PRIVATE_PARTICIPANT_ZIP --participant-sha256 TRUSTED_PARTICIPANT_SHA256 --diagnostic-zip REVIEWED_DIAGNOSTIC_ZIP --diagnostic-sha256 TRUSTED_DIAGNOSTIC_SHA256 --output NEW_PRIVATE_KIT.zip

For Apple Silicon use macos-arm64 and the two matching macOS archives.
The output must be outside the repository, in an existing private
administrator directory. Keep original inputs and trusted checksums.
The builder checks full ZIP hashes, target, protocol, expected launchers,
public certificate digest, source pins, bounded member sizes, paths and
macOS executable modes. It preserves regular file bytes, executable bits,
and the two original folder layouts. No nested ZIP extraction is needed.
A new READ FIRST.txt and release-kit.json describe the choices and retain
both independent source pins and input hashes. The kit is an unapproved
candidate; verification of trusted ZIPs is not malware detection, signing,
network authorization or release approval. The builder cannot establish
that the operator's trusted digests are correct or that a live service
is accessible.

No credentials, raw measurements, live DB, private configuration, or
combined kit are uploaded to the repository or CI. The existing diagnostic
distribution workflow builds public local-only candidate ZIPs pinned to
its exact head commit, with --setup-only verification. New diagnostic
measurements at that commit are not implicitly compatible with historical
Stage 87/88 records, even though the optional Advisor UI can read those
records under their explicit reviewed policy.

## Acceptance on the target machines

| Gate | Required evidence |
| --- | --- |
| Assembly | Original inputs match independently recorded SHA-256; output CRC, regular-file contents and executable modes match; exact pins recorded |
| Extract and launch | Native Windows x64 and macOS arm64; path with spaces; OS trust restrictions respected; no preinstalled Python/Git/uv required |
| Normal test | START to local report wall time; 12 valid metrics or clearly labeled partial; actual browser report and practical settings; no automatic REGISTER |
| Ranking | View Rankings independently; saved registration without new measurement; only explicit consent; correct pinned series and trusted HTTPS |
| Optional diagnostic | Independent checkout and outputs; report opens; exact tested-workload filters; no ranking calls |
| Operations | Existing approved lab-network restrictions, lifecycle, backup and restore verification; no new network exposure |

Previously accepted evidence may be reused for the unchanged individual
packages where its pins and conditions match. A combined archive must
still be checked after extraction; CI fixtures are not physical desktop,
live service, or runtime evidence. Do not force another full diagnostic
run simply to validate a presentation-only change. Use the existing
Stage 87/88 evidence for offline Advisor acceptance. Mark unresolved
gates open; obtain maintainer review before merging or distributing.
