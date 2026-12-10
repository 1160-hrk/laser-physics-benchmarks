# Noncommuting TDSE method diagnostic

    uv run --locked --python 3.12 laserbench tdse-methods --model noncommuting-chain-v1 --n 1024 --bandwidth 60 --duration 40 --coupling 1 --threads 1 --output-dir ../noncommuting

This adds a separate custom model; the original reducible chain and all
ranked workload identities remain unchanged. In dimensionless units
(hbar=1), H(t)=D+a(t)K, D linearly spaced over bandwidth B, K a
real nearest-neighbor chain with coupling g, and a(t)=0.6+0.4 cos(2 pi
t/t_f). The normalized initial state is exp(0.13 i j)/sqrt(n).
For distinct envelope values, [H(t),H(s)]=(a(s)-a(t))[D,K] is nonzero
for positive B,g and n>1. No analytic reduction to a single exponential
of K. Still a synthetic uniform chain, not a CO2 Hamiltonian.

Compare the existing five candidate representations at the same solver
tolerances and requested thread count. Sample complex states at t_f/4,
t_f/2, 3t_f/4 and t_f. Dense Radau uses a dense conversion of the common
real Jacobian; the conversion is timed. The direct stencil candidate
avoids matrix multiplication, although setup constructs a CSR chain.
No candidate uses the reference algorithm to evolve its state.

The independent reference integrates the interaction-picture equation
using fixed-step classical RK4 with a direct nearest-neighbor stencil;
the phase factors depend on the constant adjacent energy gap. Transform
back to the original picture at each checkpoint. Double the step count
until two consecutive maximum checkpoint differences and corresponding
norm errors are <=1e-7. Initial step count depends on duration, coupling
and adjacent energy gap; cap at 65536 steps and 100 million accumulated
state-steps, whichever is reached first. Budget failure invalidates the
trial rather than silently relaxing accuracy. Reference computed during
validation outside timed compute and setup; cache one result per worker,
so the timed repetition can reuse the warmup reference. No reference
data shared between worker processes.

Require maximum complex-state L2 difference + 1e-7 <=2e-6 and maximum
norm error <=2e-6, retaining per-checkpoint errors and refinement history.
These checks are empirical convergence evidence, not a rigorous global
error bound or continuous trajectory guarantee. Independent small dense
tight-tolerance integration checks the reference in tests. Large cases
may fail reference budget or per-worker timeout. No rank, upload,
automatic tuning of tolerances, or claim of solver optimality beyond
tested settings. Joint method/thread search and more realistic sparse
Hamiltonian families remain separate work.
