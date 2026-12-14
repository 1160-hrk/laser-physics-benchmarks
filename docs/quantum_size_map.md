# Stage 83: local quantum dynamics and sparse size map

This diagnostic is independent of the participant-pilot-v4 series. It
does not change its case registry, inputs, tolerances, scoring, server,
dependency lock or distribution. All cases are synthetic and unranked.
The initial request uses one native thread; run separate maps at other
feasible requested counts if needed. The mixed process/thread advisor is
a later stage.

## Fixed sizes and models

| Tier | TDSE basis dimension | Lindblad Hilbert dimension | Sparse matvec dimension |
| --- | ---: | ---: | ---: |
| 1 | 128 | 24 | 4096 |
| 2 | 512 | 64 | 16384 |
| 3 | 2048 | 192 | 65536 |
| 4 (opt-in) | 8192 | 512 | 262144 |

TDSE uses the existing analytically reducible driven open chain
(hbar=1), with dimensionless end time 4, diagonal spectral span 2 or 30,
distributed normalized initial state, rtol=1e-8, atol=1e-10, and
state/norm tolerance 2e-6. See the existing custom TDSE contract.
Compare DOP853 CSR, dense and stencil, and real-split Radau sparse CSC
and dense Jacobians. Dense Radau is included through N=512, dense DOP853
through N=2048, for a bounded diagnostic scope, not as a statement that
larger matrices cannot run. All methods at the same point solve exactly
the same model to the same tolerances. Spectral span is not a rigorous
stiffness measure; the model has an analytic interaction-picture
reduction and is not a generic noncommuting molecular Hamiltonian.

Lindblad uses the existing matrix-free DOP853 chain with uniform decay
to a dark sink, gamma=0.08, end time 4, identical rtol/atol and tolerance.
The state has N squared complex elements. It does not build an explicit
N squared by N squared Liouvillian. Reference density, trace,
Hermiticity and positivity checks are unchanged from QD03. Duration is
held fixed across sizes (unlike existing ranked profiles), with distinct
local case identity. Estimated storage includes a conservative allowance
for solver work arrays and validation, not a peak-RSS guarantee.

The independent sparse matvec case uses a deterministic complex banded
CSR matrix with half-width w=1,4,16, nnz=(2w+1)N-w(w+1), weights
1/(1+abs(k)) + i*k/(1+abs(k))^2 on diagonal offset k, and input
cos(0.13 j)+i sin(0.27 j). Repeat 16 products of the same input. Validate
the result against independent shifted-vector arithmetic and exact nnz,
with relative L2 tolerance 1e-10. This separates size and connectivity
for the kernel but does not measure a time-dependent Hamiltonian with
arbitrary sparsity or fill-in. No claim of general sparse-solver scaling.

## Timing and evidence

Use the existing isolated custom TDSE runner. New density and CSR cases
use a separate diagnostic subprocess entry point and existing worker
timing, warmup and validation logic. Each setting requires three
independent valid trials, one warmup and one timed calculation per trial.
Record compute and setup separately, solver work counts (nfev, njev,
nlu), error metrics, sparse nonzero-element visits per second, and
process peak RSS if all observations use the same measurement method.
Peak RSS includes the entire worker, warmup and validation; it is not
the solver-only memory footprint. It is not directly comparable across
different OS measurement methods.

Only complete TDSE points with every selected method confirmed get a
fastest compute and fastest setup+compute method. Incomplete points
retain valid individual medians but no winner. Environment or CPU-scope
drift suppresses winners. No inference outside measured points.

## Run

Use the exact reviewed clean checkout and existing Python 3.12 lock:

    uv run --locked --python 3.12 python scripts/characterize_quantum.py --commit REVIEWED_FULL_COMMIT --output-dir ../quantum-map --budget 900

For a short first measurement use --tiers 1, or --kinds tdse lindblad
to restrict the plan. --tiers 4 adds the large sizes; increase --budget
if needed. --threads selects a feasible native thread request, not
verified active concurrency. A different thread request needs a separate
output directory. The overall time budget is best effort; each point
shares remaining time and individual worker timeouts preserve some budget
for peer methods. Slow dense methods can remain incomplete. Memory
admission uses half of currently available memory; skips and timeouts
are not zero scores. The report and raw JSON remain local.

## Limits and validation

CI verifies small numerical cases and orchestration; hardware performance
must be measured independently. Next gates include repeated actual
measurements, noncommuting driven models at controlled sizes, larger
Lindblad cases where memory permits, solver-specific scaling and
process/thread optimization. No ranking migration or automatic changes
to a user's research code or environment.
