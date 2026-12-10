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
confirm strongest setting and valid one-thread baseline (or next best
if baseline is strongest or unavailable) in three fresh trials each.
Process screen uses 2 active s, confirmation 4 active s, full batches
and evidence replay. Short screening and confirmation duration must
be calibrated for noise and startup overhead. No guarantee of global
optimum. Sequential finalist confirmation can have order bias.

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
