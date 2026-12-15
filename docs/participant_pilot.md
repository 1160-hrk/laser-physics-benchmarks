# Short participant calibration candidate, revision 3

    uv run --locked --python 3.12 laserbench participant-pilot --output-dir ../participant-pilot

The twelve metric identities remain unchanged: QD01 Standard, QD02 Quick,
QD03 Quick, NL02 Quick, OP02 Quick, LS03 Quick core latency; NM01 Quick
and Standard, NM02 Standard, NM04 Standard native latency; QD02 Quick
process throughput; Standard memory triad. No new workloads, changes to
numerical tolerance, or automatic resizing. Pilot-v2 measurements are
calibration evidence only, not eligible for the new protocol.

Pilot-v3 runs an unscored numerical startup probe (15 s timeout), then
seven timed repetitions after one warmup for each core case. The first
core case may retry once only after a recorded timeout, within its
25 s slot; a validation failure never triggers retry. Native trials
use three timed repetitions per fresh warmed launch; the candidate
value is the median of three independent launch medians. Process and
memory definitions and active targets remain unchanged.

The grid adds four threads/workers and, at 32 or more available slots,
one quarter of the feasible limit. Always include one and the feasible
maximum, physical count if feasible, half and two, deduplicated; at
most seven conditions. Confirm the top two screens in alternating
order with three independent launches each. Native and memory may
confirm a third, smaller resource candidate if it achieved at least
90% of the best screened rate. Process stays at two finalists.
Show the discrete confirmed settings reaching 95% of the best
confirmed rate (not an interpolated interval or confidence interval).
Incomplete searches are partial or unavailable.

Slots: startup 15, core 25 each, process 140, native 60 each, memory 55.
The nominal caps sum to 600 s; actual unused time is available to later
stages, with global admission ending at 585 s. These are caps, not
guaranteed allocations: slow machines can run out of time before
later stages. No hard process-tree deadline; startup, cleanup and
report writes can overshoot. Process and memory constraints are retained.

Calibration (clean locked checkout):

    uv run --locked --python 3.12 python scripts/calibrate_participant.py --commit FULL_COMMIT --output-dir ../participant-calibration --repeats 2 --ac yes --power-mode normal

The earlier two-machine pilot-v2 rehearsal completed in roughly
1.5–3.5 minutes per run, with one first-core timeout and variability
in short core calculations and native choices. These observations
motivate v3 but do not demonstrate its runtime or reproducibility.
No machine identifiers or individual measurement archives are committed.
Physical v3 calibration on the two initial machines is documented in the
[calibration review](participant_v3_calibration_review.md). Many-core
and clean-machine distribution acceptance remain open. The calibration ZIP retains JSON/HTML and each exact participant-submission ZIP,
with its independently replayed projection and SHA-256 on successful verification.
SQLite is excluded. Calibration revision 2 uses the same independent inspector as
the participant ranking. A run must agree on metric eligibility, values, fastest
and recommended settings, and confirmed near-best choices; failed replay retains
raw evidence but excludes the run from repeatability summaries and complete status.
The measurement wall time excludes post-run archival/replay; overall calibration
wall time includes it. No upload, reference selection or rank initialization.

Review every metric's max/min ratio and recommended-setting stability across
repetitions, together with wall time, full coverage, raw trials, environment
and CPU scope. Calibration evidence revision 3 includes a provisional repeatability review:
flag any metric whose maximum/minimum ratio exceeds 1.05, or has fewer than
two valid repetitions or incomplete coverage. For parallel metrics, intersect
the sets of independently confirmed near-best settings from every run. A
changed fastest or recommended setting is not itself a failure if a common
confirmed near-best setting exists; an empty intersection requires review.
A common setting is evidence for robustness over the observed repetitions only,
not a statistical confidence bound or an automatic new recommendation. The 5%
ratio is a provisional diagnostic threshold, not a frozen scoring criterion.
A complete calibration means full coverage within budget and successful replay,
not a frozen scoring reference or a repeatability pass.
Select a reference only after reviewing physical measurements. The participant
release uses fresh v3 results only; no legacy ranking migration or backward
compatibility is required. Existing legacy data and running services are not
modified by calibration.

MVP priority: no Extended eigensystem or additional custom tuning
required. Retain the calibrated twelve-metric scope for the proposed initial lab pilot;
use the exact measurement commit and lock in the calibration review.

## Offline calibration review

On the reviewed audit checkout, run:

    uv run --locked --python 3.12 python scripts/audit_participant_calibration.py PATH_TO_EVIDENCE_ZIP --commit FULL_MEASUREMENT_COMMIT --lock-sha256 APPROVED_LOCK_SHA256 --sha256 EVIDENCE_SHA256 --output audit.json

Use the previously recorded evidence digest, approved measurement commit and
lock digest rather than accepting provenance from the submitted summary.
The audit does not extract files, run numerical workloads, or contact a server.
It bounds archive sizes and paths, replays verified inner submission archives,
checks their raw trial hashes against the outer copies, compares saved
projections, and rebuilds repeatability statistics from eligible runs.
Rejected/unavailable replay runs remain ineligible; incomplete or interrupted
calibration is not promoted to complete. A successful audit demonstrates
internal evidence consistency, not authenticated physical timings,
machine identity, or release approval. Only calibration evidence revision 3
is accepted; no legacy migration is provided.
