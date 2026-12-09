# Run a benchmark locally

For ordinary lab users, **Standard is the default**. From a clean checkout of the same reviewed commit on each machine:

    uv sync --locked
    uv run --locked laserbench benchmark

Keep the computer awake, connected to AC power and free of other heavy workloads. The command runs on your own machine, not on GitHub's CI servers. A new timestamped directory under results/ contains raw JSON, HTML reports and benchmark.zip. No result is uploaded automatically.

| Mode | Command | Target duration (design goal, not a guarantee) |
| --- | --- | --- |
| Quick | uv run --locked laserbench benchmark --profile quick | 1–3 minutes |
| Standard (default) | uv run --locked laserbench benchmark | 5–10 minutes |
| Standard with optional chemistry | uv run --locked --extra chemistry laserbench benchmark --chemistry | longer |
| Extended | uv run --locked laserbench benchmark --profile extended | 15–30 minutes |
| Endurance | see below | selected duration |

Quick and Standard use the existing fixed 16 core cases, one native thread, one warm-up and three timed repetitions. Standard additionally repeats NM01, NM02 and NM04 with min(4, usable CPUs) requested native threads when more than one CPU is usable. The one-thread core measurements remain unchanged. It also runs the existing PS02 QD02 **Quick** workload (32 fixed jobs per setting), not the slower QD02 Standard sweep. This is deliberate: the suite name and individual workload profile are distinct. Worker settings are one, physical-core count if known and distinct from available logical CPUs, and auto (affinity-aware available logical CPUs); duplicates are omitted. Numeric worker comparisons require the same requested count; auto compares available machine capacity. Physical-core settings are not pinned to physical cores. Auto can be capped by available RAM, CPU affinity or the 32-job workload; capped runs are diagnostic, not comparable. On machines with more than 32 usable logical CPUs, this short sweep cannot establish full-machine capacity. The full 1,2,4,8,auto PS02 sweep remains available for calibration. The short suite is not the full-sweep release audit protocol.

Chemistry is opt-in: install the locked extra with uv sync --locked --extra chemistry. Both chemistry cases are written separately so their absence or failure does not change the core workload or its aggregate. Extended runs the 16 larger core cases with one warm-up and one timed repetition; the older cold initial validation remains a separate developer workflow. Extended chemistry is not implemented. The target times are not measured for the new wrapper and depend strongly on machine, memory guard, validation, startup and background load. Each worker timeout defaults to 1800 seconds; it is not a whole-suite deadline.

Results are saved after each serial case. The manifest records selected cases, worker options, self-reported power conditions (use --ac yes --power-mode normal if applicable), start/end environment, lock digest if available, status and output SHA-256. Completed JSON files and manifest are bundled even on ordinary interruption. Partial files remain diagnostic; do not treat an incomplete suite as a completed benchmark. The local HTML reports show measurements; no official reference score exists yet. Compare core.json to core.json using the existing compare command. Parallel results must be compared separately; missing worker settings are not zero. No automatic ranking, upload, or collection of private paths is intended; review before sharing. The raw SQLite journal stays local, outside the ZIP.

## Operating guidance

A completed suite produces guidance.html and guidance.json. The latter is included in benchmark.zip. Each measured case has a workload-specific starting strategy (process-level parallelism, vectorization, native BLAS/FFT/PySCF threads or memory constraints). These are not universal optimum settings.

For QD02 Quick only, the report lists validated, uninterrupted, uncapped throughput, speedup and efficiency; it selects the smallest tested worker count within 5% of the fastest tested throughput. This is a policy for avoiding marginal additional concurrency, not a statistical confidence interval or an energy measurement. The fastest measured setting is shown separately. A valid one-worker baseline is required.

For the three native-thread probes, compare the same identity and repeat/warm-up policy. Select the higher requested count only if median time decreases by at least 5% and the observed timing ranges do not overlap; otherwise recommend one thread as a conservative starting point. The report labels requested counts and observed library pool metadata, not verified actual concurrency. Other cases have no measured native-thread optimum. For actual research workloads, rerun at representative sizes, test a few thread/process configurations, check numerical validity, and minimize oversubscription. For example:

    uv run --locked laserbench run --profile standard --case NL02 --threads 1 --output results/nl02-t1.json
    uv run --locked laserbench run --profile standard --case NL02 --threads 4 --output results/nl02-t4.json

Compare valid raw compute medians and timing ranges manually for this within-machine thread experiment. The normal compare command deliberately rejects different thread policies for hardware indices. For process-level TDSE tuning use the full QD01/QD02 sweep commands. Do not assume QD02 Quick's optimal worker count transfers to a different solver, basis size, FFT grid, chemistry calculation or GPU. The small additional probes are included in the runtime target but have not yet been timed end to end on actual machines.

## Optional endurance

For a short stability check, use:

    uv run --locked laserbench endurance --benchmark QD02 --profile standard --engine warm --workers auto --hours 0.25 --timeout 1800 --output results/endurance-15min.json

For a dedicated compute node, select the measured worker count and longer active-time budget. For example, an eight-worker configuration:

    uv run --locked laserbench endurance --benchmark QD02 --profile standard --engine warm --workers 8 --hours 8 --timeout 1800 --output results/endurance-8h.json

Keep power and cooling stable, prevent system sleep, and save the JSON and adjacent .sqlite3 journal. Use a new output name per run. Read [EN02 details](warm_endurance.md) for timing, resource samples, interruption and resume. Eight-hour operation is **not required** for Standard, ranking eligibility or ordinary users. Do not run it on shared CI runners. Wall power and temperature are not measured. Generate a local report after completion:

    uv run --locked laserbench report results/endurance-8h.json --format html --output results/endurance-8h.html

Developer diagnostics, full sweeps, calibration bundles and legacy run commands remain unchanged.
