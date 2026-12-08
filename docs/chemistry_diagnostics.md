# CH01/CH02 performance diagnostics (not benchmark scores)

The first Mac/Windows preview measurements suggested a substantial reversal for benzene/cc-pVDZ chemistry versus smaller CO2 workloads. The cause is not established. This diagnostic is intended to localize the difference without changing the existing CH01/CH02 timings or validation criteria.

    uv run --locked --extra chemistry laserbench diagnose-chemistry --profile standard --threads 1 --repeats 3 --output results/chemistry-diagnostic.json

Use the same clean commit and dependency lock on both machines. Each case executes in the existing isolated PySCF worker with parent-owned scratch and a validated warm-up. For each repetition the original chemistry parameters and numerical validation are reused. The instrumented compute path constructs the same SCF/MP2 objects and calls the same kernels, while wrapping selected methods to observe elapsed wall and process CPU time. The separate timed scope is chemistry-instrumented-v1; diagnostic JSON has kind chemistry-diagnostic, is unscored, and must not be submitted to comparison/ranking as ordinary benchmark results. No extra dependencies.

Phases:

- RHF and RKS separately: construction, SCF kernel, initial guess, core Hamiltonian, overlap, effective potential, J/K calls and eigensolver.
- RKS also measures observed grid build and numerical XC integration (nr_rks).
- MP2 construction, complete kernel and AO-to-MO transformation (ao2mo), when called by the actual kernel. The kernel remainder includes other work and possible I/O, not just the amplitude contraction. AO integral generation and contraction are not separately isolated within J/K or AO2MO.
- Per-phase calls, inclusive wall time and process CPU time, exclusive time after subtracting directly nested instrumented phases. Inclusive values overlap; do not sum them. Exclusive values partition the instrumented compute tree, up to timer/observer overhead. A missing phase means no observed call, not necessarily zero underlying work.
- SCF cycles when exposed, cached AO ERI bytes, grid points, MP2 occupied-virtual integral storage type and shape, plus the original energies and numerical checks.
- NumPy/SciPy BLAS/LAPACK build metadata, observable native runtime pools, PySCF OpenMP thread count, LibXC version where available. Build configuration is not runtime thread verification. Process CPU/wall is a rough utilization proxy, not an exact thread count. Paths are not exported.

The wrappers perturb timing slightly, particularly for tiny operations. No separate disk I/O instrumentation, per-native-library CPU attribution or complete native thread tracing. Never infer a causal explanation merely from a faster phase or different BLAS build. Compare measured phase costs, convergence/call counts, storage and numerical results; investigate additional hypotheses separately. The existing benchmark case revisions and input digests remain unchanged. The diagnostic itself is revision 1. Official scoring remains disabled.

For the controlled memory-budget and process-lifecycle follow-up, see [memory/lifecycle diagnostic](chemistry_memory.md).
