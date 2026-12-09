# Scientific reference review

This is a supplemental, untimed numerical check, not a hardware benchmark or official release authorization. The production models and timing/validation contracts are unchanged.

## Quantum dynamics

Run from the locked environment with native-library thread counts set to one before Python imports NumPy:

    uv run --locked python scripts/review_quantum.py

The separate Linux CI job configures these thread limits and runs the three Standard cases once each, then the three Quick cases at ordinary and tenfold tighter local solver tolerances (nine integrations). It records the independently recomputed state or density-matrix error, the existing production validator result, and the tighter/ordinary error ratio. All nine results must be finite and meet the existing case validation tolerance. The refinement ratio is reported, not used as a monotonicity requirement. Tightened Quick runs are diagnostics, never new benchmark identities.

For QD01 and QD02, transform to the interaction picture: the Hamiltonian becomes a(t)K, with K the open nearest-neighbor chain. All interaction-picture Hamiltonians commute, so the propagator is exp(-i K theta), with theta = 0.6 T at the final observation time T. Independently reconstruct the specified initial state and diagonal frequencies, and use the explicit orthonormal eigenvectors V_jk = sqrt(2/(n+1)) sin(pi j k/(n+1)) and eigenvalues lambda_k = 2 cos(pi k/(n+1)), j,k = 1,...,n. Compute the modal sum in blocks of 128, without the production DST reference or its preparation helpers, and multiply by exp(-i D T).

For QD03, let u be the independently evolved excited-subspace initial amplitude (initial norm squared 1/2) and q = exp(-gamma T). The exact excited block is q u u^dagger, the sink population is 1-q/2, and the excited-to-sink coherence column is sqrt(q/2) u. The Hermitian conjugate gives the opposite coherence row. Compare the entire density matrix in Frobenius norm and separately report sink population, coherence and trace errors. The two-level amplitude-damping limit checks the signs and decay factors of this separate implementation.

The production solver is intentionally the object under test. This reference uses the same mathematical model, not an independent experimental model; it can detect numerical errors and preparation/reference inconsistencies but cannot establish physical realism of the synthetic Hamiltonian. Existing small-system tests also check dense explicit-jump operators and sparse Jacobian directional derivatives. Full Standard calculations against this reference are distinct from full-size solver-tolerance convergence or independent external chemistry energy references. No score, reference bundle or measurement changes result from this check.

## Optical propagation

Run `uv run --locked python scripts/review_optical.py` with the same one-thread environment as the quantum review. The separate locked Linux job uses Standard-sized NL01 and NL02. NL01 is compared without phase alignment to the analytic fundamental soliton at the original and twice the original longitudinal step count.

For NL02 the independent numerical reference uses NumPy FFTs and symmetric linear/nonlinear splitting. The nonlinear flow is integrated with classical time-domain RK4, including the circular Raman convolution and spectral shock derivative. Its initial field, grid, response normalization and dispersion are constructed independently of production preparation helpers. This differs from the production midpoint interaction-picture RK4 discretization. At the original temporal grid, compare reference runs with four and eight times the production longitudinal step count, and require their relative field difference to be at most one quarter of the existing candidate validation tolerance. Compare the production field to the finer reference within the existing tolerance and require the production validator to pass. The quarter-budget rule is a supplemental review policy, not a rigorous reference error bound or a change to the production validation contract.

The initial 2000/4000-step reference comparison returned 1.31143e-4, above the unchanged 7.5e-5 review limit (CI job 148118486912). Increase the reference resolution to 4000/8000 steps rather than relax the limit.

A separate run doubles the temporal grid resolution while holding the window and fine longitudinal step count fixed. Every second point lies on the original grid; compare the sampled complex fields. This diagnostic includes both the change in Raman quadrature and temporal discretization, and does not prove continuum convergence. Its magnitude is reported but does not automatically reject a production case; nonfinite reference fields fail the review. All checks are untimed, use synthetic models, and do not establish experimental accuracy or release approval.

## Other Standard reviews

See the [parametric optics](parametric_review.md), [laser dynamics](laser_review.md) and [numerical kernel](kernel_review.md) supplemental reference reviews. All 16 Standard cases passed their supplemental checks in PRs #37, #39, #40, #41 and #42. These are numerical checks of the specified synthetic/discrete models, not complete scientific release approval.

## Unified evidence

The Scientific reference review workflow runs the five groups in parallel on the same checkout. Each captures the report, current Standard case metadata, commit, lock SHA-256, catalog SHA-256 and pinned package versions. The aggregate job requires exact group and row coverage (including the quantum Quick diagnostics), matching provenance, report digest, matching case metadata and successful group/row flags. It retains the complete reports and their evidence digests in the `scientific-standard-summary` artifact for 30 days. This is a consistency/coverage check, not a signature or an independent recalculation of every reported metric. Raw reports remain in the group artifacts. No hardware timings, real measurements or official scores are included. For a long-lived release review, retain the artifact separately with the reviewed source and measurement provenance.

## Remaining scientific review

Additional full-size solver tolerance and continuum/grid convergence questions remain per model (especially NL02); OP03 has less numerical error margin than OP01/OP02. Extended and target-platform evidence remain separate. Optional chemistry remains separately reviewed; the H2 integral-formula test is not an external benzene RHF/RKS/MP2 reference. The eight-hour endurance run is optional and does not gate routine Standard measurements. Release approval, private real-bundle integration, and the reviewed frozen reference remain separate gates.
