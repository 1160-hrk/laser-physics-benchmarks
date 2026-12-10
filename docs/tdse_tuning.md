# Equal-accuracy custom TDSE method comparison (unscored)

    uv run --locked --python 3.12 laserbench tdse-methods --n 1024 --bandwidth 60 --duration 40 --threads 1 --output-dir ../tdse-tune

This local diagnostic compares the same dimensionless driven open chain
as the existing TDSE reference, with hbar=1, diagonal energies linearly
spaced over bandwidth B, uniform nearest-neighbor coupling K, and
H(t)=D+a(t) exp(-iDt) K exp(iDt), a(t)=0.6+0.4 cos(2 pi t/duration).
The normalized distributed initial state is exp(0.13 i j)/sqrt(n).
All methods use rtol=1e-8, atol=1e-10, complex state in double precision
(or an equivalent real/imaginary split), and identical final-state L2
and norm error thresholds of 2e-6. The analytic interaction-picture
solution uses the DST-I diagonalization of K; an independent small
dense exponential check tests that reference.

Candidates:
- DOP853 with CSR, dense nearest-neighbor matrix, or direct stencil.
- Radau with identical sparse RHS and sparse CSC or dense real Jacobian.
  The dense Jacobian is constructed from the sparse Jacobian, then
  converted to dense; conversion is included in compute time.
No claim that these span every implementation or that Radau is always
necessary at large bandwidth. Large bandwidth alone does not establish
stiffness. The analytic chain solution is validation only, not a timed
candidate. This special reducible model does not represent arbitrary
noncommuting molecular Hamiltonians, pulse sequences or dissipation.

Each candidate receives three independent isolated worker measurements
(one warmup, one timed computation each), alternating order. Require
every repetition to meet the common accuracy threshold and reject
observable pool mismatches. Report compute and setup-plus-compute
medians separately, state/norm errors, RHS/Jacobian/LU counts, and raw
worker records. Preparation and validation are outside compute; setup
plus compute still excludes startup, warmup and validation. Skip
memory-inadmissible configurations without resizing. Per-worker timeout,
not total runtime budget. User may restrict methods to avoid expensive
dense solves. Unknown effective thread counts remain unknown. A single
thread setting is compared; repeat with other thread settings if needed.

The distinct custom-tdse profile cannot enter the fixed ranking suite.
No change to QD01/QD02 case contracts, no external uploads or user data.
No automatic recommendation for arbitrary user Hamiltonians. Future:
noncommuting reference models, convergence across tolerance/grid,
joint method/thread search and independent-job throughput.
