# Fresh-series integrated CPU candidate

Run locally with the locked environment:

    uv run --locked --python 3.12 laserbench adaptive-benchmark --output-dir results/adaptive-candidate

This is a distinct, unscored candidate contract, not Standard suite revision 1
or a legacy ranking submission. Every participating machine will be newly
measured; old measurements are not used as reference or candidate scores.

The fixed plan is: 16 Standard serial cases (three repeats and one warmup),
adaptive QD02 Quick fixed-job process throughput, and the revision-3 adaptive native
GEMM/eigh/FFT and aggregate memory-bandwidth measurements at both Standard
and Extended sizes. Each profile remains a separate metric.
Suite revision 3 pins the native confirmation and execution eligibility protocol documented in
native_capacity.md; prior suite revisions 1 and 2 archives are not accepted. The default
does not include chemistry, GPU or an endurance thermal-equilibrium score.

The manifest records each stage, validity count where available, CPU scope,
environment before/after, timing budgets and relative JSON file digests.
A failed or memory-skipped metric is not a zero score. Other stages can
complete. Partial completion is an ordinary local outcome, while interruption
and no usable result return distinct nonzero codes. All retained raw JSON
remains local. An environment change is explicitly recorded; future ranking
validation must reject comparisons with unverifiable provenance. This does
not implement server-side registration or a new score calculation.

Memory trials now run in a separate subprocess with a fixed 300-second
wall-clock timeout, including allocation and validation; timed bandwidth
remains the same algorithmic wall interval. Warmup output is poisoned before
timing so a no-op cannot pass simply by retaining the earlier answer.
No global power, affinity, or OS configuration changes are made.

The default plan is intentionally broader than legacy Standard, and its total
duration has not been calibrated. CPU/native trial timeout is not a global
suite deadline. Validate actual multi-group/NUMA use, trial duration,
repeatability, safe memory estimates and workload saturation on real machines.
Next: independently validate candidate raw metrics and the whole bundle,
define fixed coverage rules and fresh reference scores, then integrate
the launcher and ranking server. No live database migration in this stage.
