# Scientific and numerical validation

Every case must document equations, units or nondimensionalization, initial/boundary conditions, solver, precision, tolerances, validation metrics and references. Set and freeze accuracy thresholds before timing; do not tune thresholds to hardware. Tests below are requirements for implementation, not completed validations.

| Workload | Required checks |
| --- | --- |
| TDSE | two-level analytic Rabi solution; norm conservation for Hermitian H; step/tolerance convergence; sparse and independent small dense reference agreement |
| Stiff TDSE | real/imaginary split equivalent to complex evolution; sparse Jacobian checked against finite differences; solver success and converged observables |
| Lindblad | trace, Hermiticity, minimum eigenvalue within numerical tolerance, analytic amplitude/phase damping; compare to independent small Liouvillian reference; no dense N^2 by N^2 superoperator for large cases |
| Optimal control | gradient vs centered finite differences or independent adjoint check; fixed objective and iteration count; report fidelity and gradient norm |
| NLSE | analytic fundamental soliton shape and phase under stated sign convention; energy conservation in lossless case; temporal/spatial refinement and window aliasing checks |
| GNLSE | reduce to NLSE in appropriate limit; independent converged trajectory or trusted implementation; energy/photon-number checks only where physically conserved; document Raman and shock discretization |
| Three-wave mixing | analytic undepleted-pump limit, Manley–Rowe invariants with photon-flux normalization, step refinement |
| OPA/OPO | loss/injection/output accounted for in balances; linearized threshold and below-threshold decay; converged propagation and round-trip observables |
| Laser rate equations | steady state and small-signal relaxation oscillation frequency/damping under the model assumptions |
| Mode locking | deterministic initial noise; field/gain/loss updates; convergence of pulse energy, spectrum and duration; distinguish stable pulses, CW, multipulsing and Q-switched states; do not demand exact final complex phase from stochastic dynamics |
| Quantum chemistry | fixed Cartesian geometry/units, charge/spin, basis, functional, grid, SCF convergence settings; total energies against documented independently checked references; require SCF/CC convergence |
| Matrix kernels | residuals, Hermitian eigenpair checks, FFT round trip, sparse/dense agreement; checksum and operation definition for memory streams |
| Sweep/endurance | per-job validity, reproducible parameter sets, no missing/duplicate jobs, aggregate matches serial results |

## Validation tiers
1. Unit: small analytic problems and invariants.
2. Integration: full case at smoke size, deterministic inputs and result schema checks.
3. Scientific: independent reference, refinement study and sensitivity to precision; store reference generation procedure and tolerances.
4. Platform: real runs with recorded environment; CI passing is not a substitute for all architecture/backend validation.

Use scaled absolute/relative tolerances with documented rationale, not exact floating-point equality. For physical outputs near zero use an absolute scale. Never treat conservation alone as proof of accuracy. For chaotic or noise-seeded laser dynamics, use physically meaningful robust observables and independent refinement; define acceptable regimes before scoring.

Reference fixtures must have provenance, license, code/version and units. Synthetic models must be labeled as such; no claims of reproducing a particular experiment without evidence.
