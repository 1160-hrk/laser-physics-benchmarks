# PySCF memory/lifecycle diagnostic

The prior instrumented hardware measurements suggest an internal chemistry execution-path change between the first and subsequent iterations on one platform. They do not establish the cause. Keep ordinary CH01/CH02 and the prior phase diagnostic unchanged. This experiment varies the PySCF max_memory setting and process lifecycle only; molecular geometry, basis, SCF convergence criteria, precision, algorithms selected automatically by PySCF and numerical validation functions are otherwise unchanged. It does not force in-core or out-of-core algorithms.

    uv run --locked --extra chemistry laserbench diagnose-memory --profile standard --memory-mb 1024 2048 4096 --threads 1 --repeats 3 --output results/chemistry-memory.json

To isolate the MP2 case first, add --case CH02. The defaults run both CH01 and CH02, with three memory budgets and two lifecycle modes per case:

- reused: one isolated worker, one validated untimed warm-up followed by N timed iterations with full validation after each; same process throughout.
- fresh: N isolated workers, each executing a single validated chemistry solve without a preceding chemistry warm-up. Imports are outside compute timing. Startup and validation cost are separately available. This changes warm-up/cache history together with process lifetime; it is not a pure allocator intervention.

With both cases and three repetitions this means 12 configurations, 24 isolated subprocesses, and up to 42 compute-and-validation iterations. Runs are sequential across configurations. Fixed ordering is not randomized; background load, thermal history and elapsed time remain possible confounders. The same locked environment and settings should be used on both machines.

For each iteration, including warm-up, record:
- PySCF current_memory() pair in its reported MB units and psutil process RSS in bytes, before preparation, after preparation, after compute, after validation, and after deleting the prepared/result references. No explicit GC or memory trimming.
- SCF object and molecule max_memory, incore_anyway/direct_scf flags, cached AO integral bytes, before/after the kernel and each observed J/K call.
- MP2 object max_memory and associated SCF AO integral cache, before/after kernel and each observed AO-to-MO call, together with observed integral storage type.
- Existing instrumented wall/process CPU phase times, energies, iteration counts and numerical validation.

The observed values are snapshots, not peak memory or exact allocator traces. PySCF's own memory reading need not equal psutil RSS. Unavailable observations are null. Cache presence and storage type provide evidence of the computation path but are not complete branch tracing. In particular this does not measure the exact internal admission predicate, OS allocator retention or HDF5 I/O separately. Instrumentation adds overhead; timings must not be used for official benchmark scores.

The parent requires an estimated budget of max(original case memory estimate, 2 * requested max_memory in decimal bytes) within half of currently available RAM. This is a conservative admission heuristic, not a hard memory limit; a skipped case is reported explicitly. PySCF max_memory itself is not a strict cap. Use the same budget list across machines; do not change workload parameters to work around skips. The same numerical acceptance checks apply even after changing max_memory.

The output kind is chemistry-memory-diagnostic, revision 1, scored false, with per-run identity and a separate chemistry-memory-instrumented-v1 timed scope. It is not accepted by the ordinary comparison command. Each completed subprocess is saved atomically to the JSON file; interrupted experiments can leave an incomplete report. Existing output is refused; automatic resume is intentionally not implemented. Preserve failed, skipped and timeout rows; all_passed is false if any run did not pass.

Interpretation: compare reused warm-up, reused subsequent iterations, and fresh runs at the same memory budget; then examine whether raising max_memory removes cache/storage changes while retaining numerical agreement. If memory traces and timings disagree with the hypothesis, investigate implementation-specific branch conditions and allocator behavior separately. Do not infer CPU superiority from a comparison of distinct computational paths.
