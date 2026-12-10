# Short participant calibration candidate

    uv run --locked --python 3.12 laserbench participant-pilot --output-dir ../participant-pilot

This developer-only calibration candidate is deliberately separate from
the current 25-metric adaptive archive and leaderboard. It produces a
local HTML summary, JSON plan and raw trial records; it does not upload,
initialize a reference or modify the existing ranking schema.

Twelve metrics: QD01 Standard, QD02 Quick, QD03 Quick, NL02 Quick,
OP02 Quick and LS03 Quick single-thread-requested latency (three repeats
and warmup); NM01 Quick and Standard, NM02 Standard, NM04 Standard native
latency; QD02 Quick independent-process throughput; Standard memory triad.
Fixed catalog inputs, precision and numerical thresholds, no resizing.
Extended eigensystems and other optional diagnostics are not run.

Slots: 15 s per serial case, 150 s process, 65 s per native metric,
65 s memory; nominal sum 565 s, 35 s remaining for orchestration and
reporting. Global admission deadline 585 s from start. Native/memory
screen grid at most five points: one, feasible maximum, physical count
when feasible, half, two, deduplicated in that order. Process uses
the same grid within RAM admission. Screen within 45% of each slot;
confirm the two strongest valid settings in three fresh trials each,
alternating order. The baseline is screened but not necessarily confirmed.
Process screen uses 2 active s, confirmation 4 active s, full batches
and evidence replay. Short screening and confirmation duration must
be calibrated for noise and startup overhead. No guarantee of global
optimum. Alternating confirmation reduces, but does not eliminate, order bias.

Unfinished or invalid search is partial/unavailable even when a fully
confirmed setting exists. Recommendations are local only and conditional
on exact workload. Unknown effective thread counts remain unknown.
Timeouts are clipped to remaining slot time, but warm-pool startup,
cleanup, logging, report writes and final batches can overshoot.
This is an admission budget, not a hard process-tree deadline. The report
records per-metric and total wall durations and environment drift.
No measured ten-minute claim until physical calibration. The next gate
is checking correctness CI, then collecting two fresh runs on
representative physical machines and selecting the frozen MVP protocol.

## Repeatability calibration

On a clean exact checkout, use the locked environment and run:

    uv run --locked --python 3.12 python scripts/calibrate_participant.py --commit FULL_COMMIT --output-dir ../participant-calibration --repeats 2 --ac yes --power-mode normal

The script checks commit, dependency lock and clean environment before
and after runs. Record external wall time including local report writing;
setup/provisioning and packaging are separate. Report per-metric valid
runs, actual times/rates, max-to-min ratios and selected configurations.
Partial searches and environment drift do not contribute to repeatability
statistics. A complete calibration means all metrics complete and each
run within 600 seconds, not that a final ranking contract is approved.
Keep complete local journals; the local calibration-evidence.zip includes
JSON and HTML for manual review and a separate SHA-256 sidecar. Nothing
is uploaded automatically. Review contents before sharing. This protocol
revision 2 confirms the two strongest screen candidates rather than
forcing a slower baseline into the two confirmation slots. One-thread
screening is not a confirmed baseline. No changes to ranking.
