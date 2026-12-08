# Quantum dynamics: calibration preview

QD01–QD03 use dimensionless time, hbar = 1, and double precision. They are synthetic benchmark models, not simulations fitted to CO2 experiments. All candidate cases remain unscored pending real-machine calibration and release review.

| ID | Method | Quick | Standard |
| --- | --- | --- | --- |
| QD01 | Sparse driven TDSE, DOP853 | 256 states, T=20 | 2048 states, T=40 |
| QD02 | Real/imaginary split, sparse-Jacobian Radau | 128 states, T=20 | 1024 states, T=40 |
| QD03 | Matrix-free Lindblad RHS, DOP853 | 48 states, T=15 | 192 states, T=30 |

## TDSE

The Hermitian Hamiltonian is H(t) = D + a(t) exp(-iDt) K exp(iDt), where D is an equally spaced real diagonal and K is an open nearest-neighbor chain with unit couplings. The drive envelope is a(t) = 0.6 + 0.4 cos(2 pi t/T). QD01 starts at the central site. QD02 starts with normalized amplitudes of equal modulus and a deterministic phase increment of 0.13 rad between adjacent sites, so that its full diagonal frequency range is populated. The exact interaction-picture propagator is exp(-i K integral(a dt)); the laboratory-frame result includes exp(-iDt). A type-I orthonormal discrete sine transform diagonalizes K, giving an independent O(N log N) reference. The two-state limit is ordinary Rabi oscillation.

QD02 uses a wider diagonal bandwidth and real/imaginary splitting. For H=A+iB, the real generator is [[B,A],[-A,B]]. Supply an analytic sparse Jacobian to Radau. This is a multiscale oscillatory test of an implicit solver, not a claim that a unitary system is dissipatively stiff. DOP853 and Radau use different tolerances and are separate cases, not a controlled comparison of solver efficiency.

QD01: rtol=1e-8, atol=1e-10; final state L2 and norm error <=2e-6. QD02: rtol=1e-7, atol=1e-9; both errors <=2e-5. Solver success and finite state are required. All tolerances and sizes are candidate values pending independent calibration.

## Lindblad

A dark sink (state 0) is decoupled from the excited nearest-neighbor chain. Each excited state j has jump operator sqrt(gamma)|0><j|, gamma=0.08. The initial state has equal population in the sink and central excited state, with a relative phase of pi/2. The Hamiltonian in the excited subspace is a(t) K.

The commutator is evaluated using sparse matrix/dense matrix products, and the dissipator via elementwise decay and sink feeding. No N^2 by N^2 Liouvillian is constructed. The exact no-jump amplitude is the chain solution times exp(-gamma t/2); lost excited population is added to the sink. This reference tests populations, coherences and decay simultaneously.

rtol=1e-8, atol=1e-10. Require Frobenius error, trace error, Hermiticity error and negative part of the smallest eigenvalue all <=2e-6. Eigenvalue validation is outside timing. The physical model omits pure dephasing and state-dependent relaxation for now; these are follow-up cases.

## Timing and tests

Preparation is untimed; integrate to a single fixed final observation time, including RHS, solver setup, adaptive stepping, Jacobian and factorization work. No plotting or full trajectory export. Report nfev, njev, nlu for each repetition, including warm-up; these are diagnostic quantities, not scores. Validation is untimed. Tests include Rabi oscillation, independent dense exponential, explicit/implicit agreement, a centered directional finite-difference check of the sparse Jacobian, a dense explicit-jump Lindblad reference, and rejection of corrupted outputs.

The solver tolerances are local error controls, not a guarantee of global physical accuracy. Full refinement and realistic rovibrational selection-rule cases (QD04) remain follow-up work. No claim of calibration until actual machines have run these sizes.

    laserbench run --profile quick --category quantum-dynamics --threads 1
    laserbench run --profile standard --category quantum-dynamics --threads 1
