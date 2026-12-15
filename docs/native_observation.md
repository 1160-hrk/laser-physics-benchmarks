# Native execution observability (diagnostic stage)

The macOS calibration exposed empty threadpoolctl reports. Empty does not
establish a single thread, or an Accelerate backend by itself. NumPy and
SciPy build dependencies are identified separately using show_config
dicts, exporting only recognized family and sanitized version. No
build paths, compiler flags, or library file locations are retained.
Build metadata is not a runtime library-to-kernel attribution proof.
threadpoolctl 3.6.0 does not directly report Accelerate thread counts.
See upstream issue https://github.com/joblib/threadpoolctl/issues/135.
No new backend is installed and no undocumented native symbols are called.

For each timed compute, record process CPU seconds and the ratio of
process CPU time to elapsed wall time (average host CPU equivalents).
The timer includes all process threads, not just a particular BLAS pool.
It cannot identify physical cores, SIMD/AMX utilization, occupancy,
or exact instantaneous thread counts. Pool limits and CPU equivalents
are different evidence. A ratio near one is not proof of a hard cap.
The existing wall-time metric and numerical workload remain unchanged,
with two additional clock reads around the compute region; remeasure
under the eventual reviewed commit. No retrospective rescore.

The standalone scripts/probe_native.py runs fixed native kernels at the
initial thread grid and records timings, numerical checks, reported
pools, build identity and CPU equivalents. It is local-only, non-scoring,
and does not change affinity or global settings. Use standard first;
extended can take substantial time. Stage wall durations are also
recorded in new adaptive suite manifests. A returned interruption now
stops the suite rather than continuing to later stages.

Next investigate observed native control on actual macOS and Windows,
then design a revised search/confirmation protocol that always confirms
a valid one-thread baseline and avoids redundant full-size warmups.
Do not infer that the current selected count is globally optimal.
