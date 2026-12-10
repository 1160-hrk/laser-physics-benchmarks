# Workload-specific recommendations (unscored)

The current adaptive archive contains fixed-size numerical benchmarks and
independent confirmations. The participant launcher automatically writes
workload-guidance.html beside the validated archive, before upload. The
machine detail page also includes the recommendations. Offline regeneration:

    uv run --locked --python 3.12 laserbench adaptive-guidance ARCHIVE --commit COMMIT --lock-sha256 LOCK --output guidance.html

This checks the archive under the same current measurement contract. It
does not accept arbitrary user-authored projections for CLI input.

For each supported workload show Quick, Standard and Extended where
defined, the exact parameter dictionary, precision, algorithm, backend
and per-job memory estimate. The native latency recommendation is available
only for the measured NM01/NM02/NM04 profile; independent process throughput
only for QD02 Quick; streaming bandwidth for the two fixed footprints.
Choose the smallest independently confirmed parallelism with at least 95%
of the best measured rate (reciprocal time for latency). Show the fastest
confirmed setting separately, raw confirmation samples, and fixed-size
Standard baseline where available. No score or rank is changed.
The 95% threshold is an operational preference, not statistical confidence.

Unmeasured combinations show general algorithm and execution guidance;
do not interpolate recommended parallelism to a new size or different
algorithm, estimate actual user job time, or claim global optimum.
Check current CPU allocation and RAM before launching a real workload.
Do not relax precision/tolerances without validating accuracy.

Hybrid/latency/NUMA diagnostics remain separate and unscored. Their
recommendations and arbitrary-size custom calibration require a later
validated contract. The current report is a static table, not an
interactive custom-problem optimizer. No changes to numerical workload
sizes or ranking policy. Full real-machine guidance quality still needs
calibration.
