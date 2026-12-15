# Stage 86: integrated diagnostic runner

This optional local suite runs existing diagnostic stages sequentially,
shares a best-effort wall-clock budget, and builds a raw-validated
Workload Advisor. It does not change the existing v4 participant
benchmark, reference, server, dependency lock, or scoring. It is not
the routine ten-minute lab benchmark.

## Profiles

| Stage | Focused (900 s initial budget) | Full (3600 s initial budget) |
| --- | --- | --- |
| Native | Tiers 1-2; weight 4 | Tiers 1-3; weight 35 |
| FFT shape | Tier 1; weight 4 | Tiers 1-2; weight 20 |
| Memory | e=12,18,22,24; weight 2 | Default sizes through 384 MiB; weight 15 |
| Quantum | Not selected | Tiers 1-2, all families; weight 20 |
| Hybrid | Not selected | Tier 1, all families; weight 25 |

Stage 88 increases the Full native weight and uses fixed native tier weights 1, 2, 4, 8 within its allocated wall budget; unused time rolls forward. The Focused stage weights and global budgets are unchanged. These are calibration targets, not measured completion times.
Fixed profile workloads are unchanged across machines. Each stage gets
a share of the remaining wall time proportional to its weight, with
a minimum allocation of 30 seconds when feasible and the existing stage
maximum. Unused time rolls forward. Fifteen seconds are initially
reserved for report assembly. The overall clock includes stage execution,
raw evidence inspection and report generation; preflight/environment
setup and process cleanup can incur overhead, and there is no hard
wall deadline. The suite never launches two measurement stages
concurrently. The time budget may be too small for complete searches,
particularly on high-core-count or slower systems. Increase the budget
or select a smaller set of stages rather than relaxing numerical gates.

## Run

From a reviewed clean checkout with the existing Python 3.12 lock:

    uv run --locked --python 3.12 python scripts/run_diagnostics.py --commit REVIEWED_FULL_COMMIT --alias machine-a --output-dir ../diagnostics-focused

Use a short nonpersonal ASCII alias, and a new output directory outside
the checkout. For detailed measurement add --profile full. To customize
time, add --budget SECONDS (45 to 14400). To investigate one subsystem,
select --stages fft or --profile full --stages hybrid. Stage ordering is
fixed by the chosen profile, not the order of command arguments.
Use the same reviewed commit and profile on all compared machines.
The actual feasible candidate grid can still differ across machines.

The optional --fftw flag requires the separately installed pinned
pyFFTW environment described in optional_fftw.md. Use uv run --locked
--no-sync in that environment; the flag never downloads or installs
anything. BLAS/MKL environment comparison remains a separate explicit
workflow (blas_environment_comparison.md); the suite does not install
or switch numerical libraries. Those results can be supplied directly
to the standalone Workload Advisor.

## Results

- diagnostics.json and index.html: profile, stage plan, allocated
  budgets, observed times, stage states, eligibility counts and links.
- Stage subdirectories: original raw data and local reports.
- advisor/: combined report if at least one eligible source header exists
  and suite-level environment and CPU-scope metadata are stable.

Every eligible stage is checked through the Workload Advisor evidence
reader. A partial stage may still supply complete eligible points.
A failed stage does not prevent later measurements if budget remains.
A skipped, timed-out or invalid result is not a zero score. Operator
interrupt stops the remaining stages and preserves evidence without
producing a new integrated advisor. Environment drift at suite level
suppresses the combined advisor; original stage results are retained.
If no complete point is eligible, the report explicitly shows missing
coverage. No automatic upload, ranking submission or system change.

## Acceptance and next step

Unit tests exercise sequential execution, budget redistribution, failure
and interruption paths, metadata drift, and the actual advisor reader
using native diagnostic fixtures. CI is not real-machine validation.
The default profiles and budgets must be measured on M4 Pro and Xeon
before a user-facing distribution. If coverage is poor, refine the
budget/selection policy from measured stage costs without changing
fixed workload identities. Portable diagnostic ZIPs and a double-click
launcher remain separate work. Preserve the existing participant MVP.
