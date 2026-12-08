# Benchmark protocol

## Comparability
A case is identified by stable ID, case revision, workload profile, input digest, algorithm, numerical precision, backend and timed-scope version. Record software versions and thread settings. A hardware comparison uses identical case revision, workload, backend/algorithm, precision and thread policy; library differences remain environmental confounders. An optimized-system comparison may use different backends but must meet the same accuracy target and be labeled separately. Do not conflate them.

## Timing
Use monotonic wall-clock time (`perf_counter_ns`). Prepare deterministic inputs outside the timed region unless setup itself is the defined workload. Report setup, compute and validation separately. Perform one untimed warm-up by default (explicitly report exceptions), at least three timed repetitions for quick/standard where feasible, and report raw times, median and spread. For costly extended cases allow one repetition, label it. Synchronize asynchronous backends at timing boundaries. Distinguish cold/JIT compile from steady-state execution. Validate every measured output; failures are ineligible. Do not time plotting or unrelated I/O.

## Threading and throughput
Reference serial mode uses one worker and one native thread, configured before imports (BLAS/OpenMP/FFT). Verify observable thread pools; report unknowns. A multithreaded mode declares requested and effective native threads. Sweep mode runs a fixed set of distinct jobs using 1,2,4,8 and available logical CPU counts where feasible; one native thread per worker. Count validated completed jobs per elapsed second, including scheduling overhead; report worker start-up separately where possible. Use spawn-compatible entry points. No unbounded parallelism. Estimate per-worker memory and skip or cap unsafe configurations explicitly; capped runs are labeled by actual worker count. Report per-job latency and failed jobs.

## Environment and resource usage
Record CPU model, logical/physical cores when available, architecture, RAM, OS and WSL/native status, Python and package versions, BLAS/FFT backend, Git commit and dirty flag, power mode, requested/effective workers and threads. Run plugged in, stable power mode, other workloads minimized; record exceptions. Record RSS with measurement method and scope (single process or process tree); distinguish unavailable data from zero. Do not compare incompatible RSS methods without caveat. Temperature, frequency, and power optional; wall-socket energy is preferred for whole-system energy. Do not export hostnames, usernames, serials, IPs, or absolute paths.

## Scoring
Raw metrics are authoritative. For compatible time-based cases, score = 1000 * reference median time / candidate median time. For throughput, score = 1000 * candidate validated jobs/s / reference validated jobs/s. Reference is a frozen result set with provenance, initially intended to be the M4 Pro after actual measurement. No fabricated reference values. Category score uses geometric mean over a declared complete case set; report coverage, exclude invalid results, do not silently recompute over differing subsets. A partial comparison may show explicitly matched individual cases without a full score. Workload-weighted aggregates require an explicit weight profile. Do not mix single-job latency with parallel throughput without disclosure.

## Desktop retention
Estimate useful daily output using measured throughput times realistic available compute hours. Compare energy per validated job (wall power * elapsed time / completed jobs), memory capacity, stability, and availability. A Windows throughput below 10% of M4 Pro is a review trigger, not an automatic disposal rule. Endurance runs report completed work, errors, rolling throughput and elapsed time; no unattended external uploads.

## Output
JSON is authoritative; schema version, case metadata, run status (passed, invalid, skipped, timeout, error), reason, metrics and provenance required. Optional fields may be null. CSV/HTML/Markdown derived from JSON. Local outputs ignored by Git unless explicitly curated. Include exact commands needed to reproduce results without including private filesystem paths.
