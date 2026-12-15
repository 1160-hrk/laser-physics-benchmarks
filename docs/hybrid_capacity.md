# Hybrid throughput diagnostic (unscored)

Measure the same fixed Standard complex GEMM and Extended FFT jobs used
by the native capacity suite, now as concurrent independent jobs. This
is an additional diagnostic, not a replacement for single-job latency,
QD02 process throughput or any of the 25 ranking metrics.

    uv run --locked --python 3.12 laserbench hybrid-capacity --output-dir ../hybrid-test

For each workload, screen requested (processes, native threads/process)
pairs including both pure axes, CPU-filling splits and physical-count
splits. Use a logarithmic thread grid and limit nominal processes times
threads to the available CPU count. Each process gets its own fixed
input and prewarmed reusable worker; no sharing of output. Reserve half
of available memory, including the existing per-process headroom, and
recheck before each trial. No silent reduction of size or process count.

The rate is validated jobs divided by summed batch dispatch-to-result
wall time. It includes preparation, computation, validation, IPC and
batch barriers, but excludes startup/warmup and journal writes. These
are separate from single-computation timings. Each trial retains raw
per-job checks and timings in a local JSONL journal. All jobs in every
batch must validate. A failed trial does not erase successful trials.
Screen for 5 active seconds; confirm best process-only, thread-only and
genuinely mixed configurations, the top two overall, and a valid
(1,1) screen baseline, deduplicated. Each finalist gets three fresh
15-active-second pools in alternating order. The final batch can
overshoot the time budget. Compare medians without screening times.

The bounds constrain requested threads, not actual library concurrency;
unobservable pools and host CPU-time observations are retained, and
explicit GEMM pool mismatches invalidate that trial. FFT workers are
passed explicitly. No affinity/NUMA binding, continuous queue scheduling,
energy measurement or exhaustive optimization. A per-process memory
estimate is not a hard peak-RSS guarantee. High core counts and large
FFT arrays can cause expensive startup or resource skips. Validate actual
hardware capacity and runtime before considering a ranked metric. No
network upload, score, package change or server integration.
