# Stage 84: size-specific process/thread throughput map

This is a separate local, unranked diagnostic. It reuses the existing
validated custom cases and persistent fixed-input worker protocol without
changing the v4 participant registry, scores, package, lock or server.

| Tier | GEMM dimension | Hermitian eigensystem | Mixed FFT length / side | Sparse Radau TDSE dimension |
| --- | ---: | ---: | --- | ---: |
| 1 | 512 | 512 | 262144 / 512 | 128 |
| 2 | 1536 | 1024 | 1048576 / 1024 | 512 |
| 3 (opt-in) | 4096 | 2048 | 4194304 / 2048 | 2048 |

TDSE uses the existing analytic driven-chain model with spectral span 30,
end time 4, distributed initial state and unchanged accuracy gates.
FFT is the existing mixed 1D/2D case, not the separate shape or optional
FFTW diagnostic. All work is deterministic and repeated at fixed input;
a real parameter sweep may have heterogeneous costs or different memory
needs. This measures repeated-job throughput, not single-job latency.

For P processes and T requested native threads per process, require
P*T <= the observed feasible logical CPU count. The memory admission
condition is P*(case estimate + 384 MiB) <= half of current available RAM.
Use the existing hybrid capacity grid: process-only and thread-only axes,
logical and physical CPU-filling splits where feasible. No affinity
changes, CPU-specific rules or oversubscription requests. The actual
number of active native threads and processor-group/NUMA coverage are
not guaranteed. Memory estimates are not peak RSS guarantees.

Each trial starts a new warm pool and validates the warmup. It then
dispatches complete batches of P independent fixed-input jobs until at
least the target active time is reached. Timing includes dispatch,
per-job preparation, compute, validation and response receipt; excludes
process startup, cleanup, parent checks and journal writes. Every batch
and job is stored in local JSONL. The parent checks case identity,
numerical validity, requested native policy and explicit FFT worker
requests where applicable. A known BLAS or TDSE pool mismatch invalidates
the setting, rather than silently assigning its rate to another setting.
No rate is eligible for a failed, truncated or invalid trial. Reconstruct
rates from the complete raw journal. Stop after at most 512 batches;
fast workloads that hit this cap before the target are incomplete.

The first half of each point's budget is for screening; the remainder
is for confirmations. Confirm the best two screened settings, best
process-only, thread-only and mixed settings, serial baseline and
least-requested near-best setting when present. Three new pools per
finalist, alternating order. Best confirmed median is descriptive even
if the screen is partial. Recommend the smallest P*T, then P, then T
achieving at least 95% of the best confirmed median rate, **only** when
the entire candidate grid and all selected confirmations are eligible
and environment/CPU scope metadata are unchanged. This is a heuristic
within tested candidates, not a statistical interval or global optimum.
Stage 88 revision 2 probes the maximum single-process native request first
for GEMM, eigensystems and TDSE. Only a numerically valid uniform lower
OpenBLAS pool observation may reduce the native threads per process.
The failed timing is never eligible. Retest the retained grid, including
the observed ceiling, with exact requests. Process-only points retain
the original logical CPU limit; FFT worker counts are unchanged. The
Advisor reconstructs the ceiling from the failed raw job or TDSE startup
evidence and independently checks the retained grid and confirmations.
Missing, mixed, invalid or generic error evidence never justifies a cap.
Raw partial results remain useful but do not yield recommendations.

## Run

Use a reviewed clean checkout and existing locked Python 3.12 runtime:

    uv run --locked --python 3.12 python scripts/characterize_hybrid.py --commit REVIEWED_FULL_COMMIT --output-dir ../hybrid-map --budget 1800

Default tiers 1-2, four workload families, one second of active screening
and three seconds of active confirmation per trial. For targeted real
machine acceptance first use --tiers 1 --kinds tdse or --kinds gemm.
For larger scope opt in to --tiers 3 and increase the budget or run one
family at a time. The budget is best effort and includes pool startup,
raw serialization, validation and teardown; process cleanup may extend
it. Slow dense workloads and large pools may remain incomplete. Increase
--trial-timeout and --budget deliberately rather than relaxing validation.
No installation, system changes, result upload or new ranking series.
Output must be a new directory outside the checkout.

## Acceptance

Tests verify bounded search, raw batch reconstruction, validation and
mismatch gates, memory refusal, drift suppression and small real warm
GEMM/TDSE workers. CI is correctness evidence, not real hardware rate
evidence. Repeat selected measured settings on real lab machines, inspect
startup cost and coverage, and integrate only eligible results into a
future advisor. Arbitrary real inputs, heterogeneous sweeps, GPU, NUMA
placement and optional backend combination are not implemented here.
