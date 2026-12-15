# Custom finite-batch tuning (unscored)

Run the same synthetic custom-sized kernels as custom-tune, but optimize
the time to complete a specified finite number of independent jobs.

    uv run --locked --python 3.12 laserbench custom-batch --case NM01 --n 768 --jobs 12 --output-dir ../batch-tune

NM01 square complex GEMM, NM02 full dense Hermitian eigensystem and NM04
combined 1D/2D FFT round trips are supported. The job count is 1..256,
deliberately bounded because every candidate really runs the complete
batch. Each job regenerates the same deterministic synthetic input;
no user data or arbitrary code execution. Not a proxy for different
solver behavior or heterogeneous job durations.

The two-dimensional grid respects requested CPU slots, job count, and
half-available-memory admission with existing worker headroom. Include
both pure axes, mixed CPU-filling splits, and near-divisor process counts.
Recheck available RAM per trial. Never silently resize or truncate jobs.
For p processes, dispatch min(p,remaining) jobs at each barrier, including
the final partial batch. Every job must pass the numerical and identity
checks. Observed BLAS mismatch is ineligible; FFT worker argument is
checked. Unknown effective threads remain unknown.

Measure pool startup (including each worker's validation warmup), batch
dispatch through result receipt (including setup, validation and IPC),
and pool shutdown. The makespan is their sum; journal writes and report
generation are excluded. This is a warmed-pool operational policy, not a
cold-start execution with no warmups. Screen the complete finite batch,
then independently repeat the same batch three times at selected pure
and mixed finalists in alternating order. Report minimum confirmed median
and lowest nominal CPU demand within 95% of its reciprocal time.

No extrapolation to other counts, untested dimensions or continuous
queue schedulers. This can take substantially longer than a single
scientific job, particularly for large eigensystems; timeout is per
worker startup/request, not a whole tuning deadline. Use small jobs
first. SIGINT stops at batch boundaries. Reports and raw JSONL stay
local. No ranking metric, network submission or participant GUI change.
Future work: bounded calibration with uncertainty-aware prediction for
large job counts and custom TDSE/optics workloads.
