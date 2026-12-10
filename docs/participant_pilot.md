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
Physical validation of v3 on both machines and a many-core machine
where feasible is still necessary. The calibration ZIP retains JSON/HTML
and excludes SQLite. The separate submission candidate archive is
validated by participant_validation; no upload or rank initialization.

MVP priority: no Extended eigensystem or additional custom tuning
required. Keep the twelve metric scope fixed pending v3 calibration.
