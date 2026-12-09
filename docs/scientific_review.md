# Scientific reference review

This is a supplemental, untimed numerical check, not a hardware benchmark or official release authorization. The production models and timing/validation contracts are unchanged.

## Quantum dynamics

Run from the locked environment with native-library thread counts set to one before Python imports NumPy:

    uv run --locked python scripts/review_quantum.py

The separate Linux CI job configures these thread limits and runs the three Standard cases once each, then the three Quick cases at ordinary and tenfold tighter local solver tolerances (nine integrations). It records the independently recomputed state or density-matrix error, the existing production validator result, and the tighter/ordinary error ratio. All nine results must be finite and meet the existing case validation tolerance. The refinement ratio is reported, not used as a monotonicity requirement. Tightened Quick runs are diagnostics, never new benchmark identities.

For QD01 and QD02, transform to the interaction picture: the Hamiltonian becomes a(t)K, with K the open nearest-neighbor chain. All interaction-picture Hamiltonians commute, so the propagator is exp(-i K theta), with theta = 0.6 T at the final observation time T. Independently reconstruct the specified initial state and diagonal frequencies, and use the explicit orthonormal eigenvectors V_jk = sqrt(2/(n+1)) sin(pi j k/(n+1)) and eigenvalues lambda_k = 2 cos(pi k/(n+1)), j,k = 1,...,n. Compute the modal sum in blocks of 128, without the production DST reference or its preparation helpers, and multiply by exp(-i D T).

For QD03, let u be the independently evolved excited-subspace initial amplitude (initial norm squared 1/2) and q = exp(-gamma T). The exact excited block is q u u^dagger, the sink population is 1-q/2, and the excited-to-sink coherence column is sqrt(q/2) u. The Hermitian conjugate gives the opposite coherence row. Compare the entire density matrix in Frobenius norm and separately report sink population, coherence and trace errors. The two-level amplitude-damping limit checks the signs and decay factors of this separate implementation.

The production solver is intentionally the object under test. This reference uses the same mathematical model, not an independent experimental model; it can detect numerical errors and preparation/reference inconsistencies but cannot establish physical realism of the synthetic Hamiltonian. Existing small-system tests also check dense explicit-jump operators and sparse Jacobian directional derivatives. Full Standard calculations against this reference are distinct from full-size solver-tolerance convergence or independent external chemistry energy references. No score, reference bundle or measurement changes result from this check.

## Remaining scientific review

The optical propagation, parametric optics, laser dynamics and numerical kernels already have smoke-level tests and/or case-specific recorded validation. Additional full-size reference/refinement evidence must be evaluated per model. Optional chemistry remains separately reviewed; the H2 integral-formula test is not an external benzene RHF/RKS/MP2 reference. The eight-hour endurance run is optional and does not gate routine Standard measurements. Release approval, private real-bundle integration, and the reviewed frozen reference remain separate gates.
