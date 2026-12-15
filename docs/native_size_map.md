# Level 2: native size characterization (experimental, unranked)

The laboratory participant-pilot-v4 series and its pinned reference remain
unchanged. This separate diagnostic maps validated compute latency against
fixed workload sizes and requested native threads. It does not register any
result, change installed libraries or OS settings, or replace the leaderboard.

## Run

Use a clean, reviewed development checkout, Python 3.12, and the existing
locked dependencies. Select its exact commit. Output must be a new directory
outside the checkout.

    uv run --locked --python 3.12 python scripts/characterize_native.py --commit REVIEWED_FULL_COMMIT --output-dir ../native-map --budget 900

For a first FFT-only diagnostic add `--cases NM04 --tiers 3 --budget 300`.
For all four tiers use `--tiers 4 --budget 1800`. Time budgets are best-effort
wall-clock allocations including worker startup and validation, not a promise
of completion; process cleanup and metadata/output overhead may extend them.
Each remaining size receives a share of remaining time; unused time rolls
forward. Default worker timeout is 60 seconds, reduced to fit the current
size budget. Do not use CI timings as hardware data.

| Tier | Complex GEMM dimension | Hermitian eigensystem dimension | Combined FFT 1D length / 2D side |
| --- | --- | --- | --- |
| 1 | 512 | 512 | 65536 / 256 |
| 2 | 1536 | 1024 | 262144 / 512 |
| 3 | 4096 | 2048 | 1048576 / 1024 |
| 4 | 8192 | 4096 | 4194304 / 2048 |

These are explicit fixed synthetic complex128 custom cases, inheriting
the existing numerical checks and fixed Standard iteration counts.
The memory admission guard uses half of current available memory and
conservative estimates, not a peak-memory guarantee. No silent size
substitution or extrapolated recommendation. Tier 4 is opt-in.

## Search and evidence

Start with one thread, feasible CPU limit, physical count where available,
half, two, four, and a quarter on larger machines. For matrix cases test the
maximum first; a valid uniform observed OpenBLAS clamp adds the reported
count as a candidate and limits this search. The clamped timing is not
eligible: the exact smaller request must be remeasured. No CPU-specific
hardcoded settings. FFT does not use BLAS pool counts as FFT thread evidence.

Each independent worker performs a warmup and one validated timed computation.
Confirm the serial baseline, top two screen settings and the smallest
screened near-best setting (if distinct), with three fresh workers each,
alternating order. Screen timings never enter confirmed medians. Recommend
the smallest confirmed count with at least 95% of best confirmed reciprocal
latency, only if the selected grid and all finalists completed validly.
Environment metadata drift suppresses recommendations. Unavailable and partial
sizes remain visible, with raw records for completed trials. No global optimum
claim, no statistical confidence interval.

The local JSON and HTML map show timing, requested counts, and measured
process CPU-time / wall-time equivalents for the timed computation.
The ratio is an observation of host process activity, not verified effective
thread count. The raw records retain numerical checks and build/pool metadata.

## Next scientific gates

- Run the exact same size plan on native Windows and Apple Silicon;
  inspect coverage, time budgets, cap retests and independent repeatability.
- Separate 1D, batched 1D and 2D FFT diagnostic workloads. Establish whether
  a given binary implements concurrent transforms, then compare alternative
  backends using fixed inputs, precision, normalization and independent checks.
  Windows MinGW SciPy 1.15.3 disables PocketFFT multithreading in its build
  configuration; this is a candidate explanation, not an identification of
  every installed binary.
- Extend to sparse/TDSE, memory working sets and process throughput across
  sizes; then compare optional backend environments with separate locks.
  No new ranking series until its contract and real-machine evidence are reviewed.

The default map does not yet measure alternative backends, separate FFT shapes,
cache sizes, memory bandwidth curves or process throughput. All remain
separate follow-up diagnostics.
