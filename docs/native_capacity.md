# Native-thread capacity candidate: revision 3

The local unscored command measures NM01 complex GEMM, NM02 Hermitian
eigendecomposition and NM04 FFT at fixed Standard or Extended sizes:

    uv run --locked --python 3.12 laserbench native-capacity --profile standard --output-dir results/native-standard

Revision 3 retains the revision-2 search and confirmation schedule and preserves workload sizes, arithmetic precision, numerical checks,
initial grid (1, powers of two, physical count if feasible, available CPU
limit) and midpoint refinement around the strongest two screen results.
It explicitly confirms one requested thread and the two strongest valid
screen settings (at most three distinct finalists). Even a failed
one-thread screen gets a planned confirmation. Report unavailable baseline
and speedup if that confirmation is not valid; a valid multi-thread
measurement remains useful.

For all workloads except Extended NM02, each screen and confirmation
launch performs one full warmup and one timed computation. Confirm each
finalist with three independent launches; alternate finalist order.
For Extended NM02 only, a fixed workload-based rule screens with one
full-size validated computation, no full-size warmup, then confirms each
finalist with one full warmup and three timed computations in a fresh
worker process. Each timed repetition regenerates and validates the
input. The grouped confirmation worker timeout is twice the ordinary
worker timeout, so grouping does not halve the budget per calculation.
Screen timings are only selection evidence and never enter the final
median. The expensive case has correlated within-process repetitions,
and cold screening can miss a warm-state optimum. Neither is treated
as proof of repeatability across independent suite runs; investigate
order effects and repeat full suites on hardware before release.

The capacity metric is the smallest median of three valid full-size
confirmation samples. Retain the validated screen curve, confirmation
samples, selected requested thread count, baseline and speedup.
Missing results are not zero. The independent archive validator
reconstructs all required candidates from raw records and does not
trust submitted summaries. Revision 2 of the integrated suite is
required; previous archives remain diagnostic only.

Requested threads are not actual active threads. Build identity,
threadpool reports and process CPU-time equivalents are diagnostics,
not a guarantee of a strict thread cap. FFT worker count is explicit;
BLAS pool metadata is not FFT concurrency evidence. OS affinity,
processor groups, library caps, hybrid cores, NUMA, thermal state and
memory bandwidth can constrain results. Best observed among tested
settings is not a proof of global optimality.

No numerical workload is reduced or substituted. On a seven-screen,
two-finalist expensive case, the previous 26 full computations become
15 (7 screen + 8 confirmation); a distinct third finalist makes 19.
Actual duration and selection quality require real-machine validation.

Revision 3 rejects observed native-pool count mismatches for GEMM/eigh,
and checks the explicit requested FFT worker count for NM04. Absent or
unobserved pool counts remain eligible, not proof of effective threads.
All timed samples must be finite and in [1e-12, 1e18] seconds. Core and
native producer/validator share the execution eligibility policy.
