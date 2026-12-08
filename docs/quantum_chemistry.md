# Optional quantum chemistry calibration preview

Use PySCF 2.15.0, pinned across platforms. Its PyPI release includes wheels for native Windows x86-64, Linux x86-64/ARM64, and macOS Intel/ARM64 (see https://pypi.org/project/pyscf/2.15.0/). The optional backend is tested separately in CI; wheel availability does not establish successful execution. WSL2 is a distinct environment, not a substitute for native Windows in comparisons.

    python -m pip install -e ".[chemistry]"
    laserbench run --profile quick --category quantum-chemistry --threads 1

Or use `uv sync --extra chemistry` once the lock is finalized. Without the extra, CH cases return a skipped result and all other cases remain runnable. Incorrect installed version is a skip with an explicit reason; a broken import is an error. Chemistry is not required for the core suite. Do not mix rankings across case sets.

| ID | Smoke | Quick | Standard |
| --- | --- | --- | --- |
| CH01 RHF + RKS/B3LYP | H2/STO-3G | CO2/cc-pVDZ | benzene/cc-pVDZ |
| CH02 RHF + conventional MP2 | H2/STO-3G | CO2/cc-pVDZ | benzene/cc-pVDZ |

Geometries are explicit fixed synthetic Cartesian coordinates in Angstrom, neutral closed-shell, spherical Gaussian basis, no symmetry reduction or geometry optimization. H2 separation 0.74 A, linear CO2 C-O 1.16 A, planar benzene approximate C-C 1.397 A and C-H 1.08 A. These are not optimized molecular geometries. All electrons correlated in MP2, no density fitting/frozen core. Real double precision. SCF uses minao initial guess, direct SCF, integral screening 1e-13, max 100 iterations, energy convergence 1e-9 Eh, orbital gradient convergence 1e-6. RKS uses B3LYP, grid level 3, NWChem pruning, no small-density grid cutoff. LibXC implementation is supplied by PySCF; versions are not assumed numerically identical across builds.

Timed scope includes full SCF(s) from scratch and, in CH02, MP2 transformation and amplitudes. Molecule construction and numerical validation are untimed. Checkpoint persistence is disabled. Revision 2 disables SCF checkpoint creation before PySCF import and assigns temporary configuration and scratch ownership to the parent, which cleans up after the worker exits. This addresses the suspected Windows open-handle cleanup issue (revision 1 returned PermissionError in CI; exact failing frame was not captured). Worker exceptions now report sanitized source basenames, function names, line numbers and OS error codes, never full paths. The scientific equations and validation gates are unchanged. The worker uses the temporary configuration and scratch directory; PySCF thread count is explicitly set and recorded as well as sanitized native pools. Memory estimates include validation but are approximate; PySCF max_memory is a target rather than a strict limit.

## Validation
Require converged HF/RKS, electron number from Tr(P S), MO orthogonality, orbital gradient norm, and total energy agreement within 1e-6 Eh against a fresh tighter SCF using a one-electron initial guess (same PySCF integral/functional backend, not independent electronic-structure software). H2 RHF additionally has a small independent analytical integral contraction test. For conventional closed-shell MP2, independently contract transformed occupied-virtual integrals with orbital denominators: E_corr = sum_ijab (ia|jb) [2(ia|jb)-(ib|ja)]/(eps_i+eps_j-eps_a-eps_b). This validates the correlation-energy contraction, not independent AO integrals; check total-energy accounting and nonpositive correlation energy for these cases. No numerical energy constants are invented. Fixed externally generated reference energies and full-size calibration are still needed before official scoring.

CCSD(T), TDDFT and larger basis sets are deferred until the core suite and memory/time budgets have been measured. Current chemistry cases are candidates, not leaderboard eligible. Reference and validation time can be significant. Windows compatibility and Apple Silicon execution are checked by CI before merge; local hardware calibration is separate.

References: https://pyscf.org/user/scf, https://pyscf.org/user/mp.html, https://pyscf.org/user/install.html. See PySCF documentation for method and library citations if using these results in publications.

For performance diagnosis without altering the original benchmarks, see [instrumented chemistry runs](chemistry_diagnostics.md).
