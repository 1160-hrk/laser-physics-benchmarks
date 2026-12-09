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


## Standard revision 3: memory budget and observed-path comparability

The real-machine memory/lifecycle calibration showed a path change with a 1024 MB PySCF budget in the reused macOS worker. At 2048 MB and 4096 MB, both tested platforms retained the AO integral cache after every observed J/K call and MP2 used NumPy arrays in all tested repetitions (fresh and reused). This motivates a fixed Standard budget of 2048 MB, not a machine-dependent setting. Smoke (128 MB) and Quick (384 MB) remain revision 2. Standard is revision 3, with a conservative 4 GiB estimated per-case memory requirement; the parent half-available-memory guard thus requires at least 8 GiB available. This is not a hard RSS bound. The numerical model, geometry, basis, convergence and validation gates remain unchanged.

Revision 3 adds a lightweight observer around the actual get_jk and ao2mo calls during the timed compute, storing only cache byte counts (null if absent) and MP2 ovov storage types. It has small nonzero timing overhead, does not force a storage path, and does not retain integral arrays. Validation is still outside the compute timing. The observation is saved per warm-up and timed iteration in checks[].chemistry_path. It is not a complete trace of internal algorithms, allocation or I/O.

A provisional Standard r3 comparison requires stable, matching observed cache presence and MP2 storage classes across all calls and all iterations, including warm-up. Mixed, unobserved, varying or mismatched paths retain raw timings but receive no comparison index. Legacy r2 pairs remain historical provisional comparisons with a warning that paths were unobserved; r2 and r3 cannot be compared as identical cases. Current-catalog aggregates exclude old Standard r2 chemistry. Schema v1 is extended additively; a numerically passed r3 Standard record must include the appropriate observation structure. Scientific validity does not imply path comparability. Chemistry remains excluded from release audit until the independent energy reference and real-machine r3 review are complete.

Run on both machines from the same reviewed clean commit:

    uv sync --locked --extra chemistry
    uv run --locked --extra chemistry laserbench run --profile standard --category quantum-chemistry --threads 1 --repeats 3 --timeout 1800 --output results/chemistry-r3.json

Do not substitute the instrumented memory-diagnostic timings for ordinary r3 measurements. Existing diagnostic results are preserved at their original revision and commit. A new Standard memory diagnostic uses the r3 base identity and conservative estimate; its separate instrumented timed scope remains unscored.
