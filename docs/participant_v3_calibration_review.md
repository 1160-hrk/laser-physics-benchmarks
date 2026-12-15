# Participant v3 physical calibration review — 2026-12-11

## Decision proposed for the first lab pilot

Retain the twelve-metric participant-pilot-v3 contract without changing
workload sizes, algorithms, accuracy, timing or parallel search. Pin the
measurement checkout to:

- Commit: `9ff1cfe019c38050594b3aff990634110ba51448`
- uv.lock SHA-256: `442183e9a5329884f16e09b28d01a682de1e588fe5f31b3e770d8d080ba39bb5`

The complete measurement contract is in [participant_pilot.md](participant_pilot.md).
Launcher, packaging and deployment changes may use later reviewed commits,
but do not implicitly change the measurement checkout or approved lock.
Historical pilot-v2 and adaptive/Standard ranking data are ineligible.

## Observed physical evidence

Two repetitions per machine, native macOS arm64 and native Windows AMD64,
AC connected and normal power mode as self-reported. Both supplied revision-3
calibration archives record the same pinned commit and lock. Each run
completed all 12 metrics and passed its local independent archive replay.
Times exclude dependency provisioning and subsequent registration.

| Platform | Measurement wall time (s), both runs | Complete metrics | Metrics with max/min <= 1.05 | Parallel metrics with common confirmed near-best choice |
| --- | --- | --- | --- | --- |
| Apple M4 Pro, 14 logical CPUs | 146.81, 123.22 | 24/24 | 9/12 | 6/6 |
| Intel Core i9-9900K, 16 logical CPUs | 282.07, 277.81 | 24/24 | 12/12 | 6/6 |

The 600-second target was met for all four runs. The Mac first startup probe
timed out, but all ranked measurements completed. Mac QD01/QD02/QD03
max/min ratios were approximately 1.149, 1.107 and 1.180, respectively.
The other nine metrics were within the provisional 5% review band.
Windows was within that band for all metrics. Both machines had at least
one independently confirmed common near-best setting for each of the six
parallel metrics.

Both external SHA-256 digests and ZIP integrity checks matched; four inner
submission archive digests, manifests and 312 mirrored raw trial digests
(162 Mac, 150 Windows) matched. The supplied raw evidence was independently
read to recompute medians, process batch rates, memory rates and finalist/
near-best choices for all 48 measurements. This review used a separate
Python check of those quantities, not execution of the repository offline
audit CLI itself; local replay success was also recorded in the archives.
Private evidence is not committed. This is consistency evidence, not
authentication of physical timings.

## Interpretation

Using per-machine two-run metric medians for a descriptive comparison,
the Mac/Windows performance ratios are 2.41 (core latency), 2.46 (native
latency), 3.43 (process throughput), and 9.09 (logical memory traffic).
Their equally weighted geometric mean is 3.69. These are descriptive
calibration statistics, not a reference archive or registered scores.

Comparing each machine's second run to its first using the same
four-group geometric aggregation gives overall ratios 1.00885 and
0.98953, respectively. Category changes and cancellation matter:
Mac core performance alone changed by about 6.86%. Two runs do not
establish a confidence interval or bound future variability. Do not
interpret small differences in the leaderboard as decisive. Mac core
variation and unobserved affinity are explicitly accepted limitations
of this initial pilot, not evidence that the 5% diagnostic is passed.
Actual thread activity is not fully observed; memory traffic is logical,
not measured physical bus bandwidth.

The observed runtime and coverage support retaining the v3 scope.
Do not increase repetitions or change scoring just to improve an
individual comparison; a changed protocol requires new calibration.
Many-core/low-memory systems and clean-machine end-to-end distribution
remain untested by these two measurements. Partial coverage remains
unranked overall. Keep further advisor features out of the pilot path.

## Reference and rollout gates

Use one exact, full-coverage M4 Pro submission archive from this calibrated
checkout, not synthetic metrics or a merged median across archives.
Select the earliest chronologically complete, independently replayed
run within budget under the recorded conditions, regardless of which
run gives a more favorable score. The startup probe is unscored; disclose
its status. Pin its exact SHA-256 privately. Re-run the repository
inspector at initialization and create a new participant DB; do not
modify the existing ranking DB or service. No reference has been
initialized by this review.

Next: prepare a private distribution and new isolated service, test
clean Windows/macOS setup and actual launcher-to-report timing, verify
consent, registration, retry, TLS, and ranking on the lab network.
Maintainer review and acceptance are still required before deployment
or integration into main. No public participant release is authorized
by these calibration results alone.
