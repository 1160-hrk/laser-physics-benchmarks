# Finite TDSE batch advisor (local and unscored)

    uv run --locked --python 3.12 laserbench tdse-batch --n 1024 --bandwidth 60 --duration 40 --jobs 12 --budget 600 --output-dir ../tdse-batch

Compare the existing custom TDSE models and methods jointly with process
and requested native thread counts for 1..256 repeated identical
synthetic jobs. Do not infer throughput for a heterogeneous parameter
sweep or a different Hamiltonian. Same numerical validation and solver
tolerances as tdse-methods. The reference is computed and checked in
each worker's warmup; the noncommuting model caches its converged
reference locally for later jobs. Check every job's state and norm
errors and reference convergence, including startup, and reject
observable native-pool mismatches. No relaxed accuracy or resizing.

Use the existing finite-job resource grid per method, with conservative
half-available-RAM admission and worker headroom. Test baselines first,
then pure axes and mixed configurations, interleaving methods.
Screen exact batches within the first half of a user budget with an
individual screen cap. Keep the best valid screen per method, best
pure/mixed axes overall, and top two overall; deduplicate. Confirm each
finalist in three independent fresh pools, fastest screens first.
Order effects and missed candidates remain possible.

Measure startup including warmup/reference work, batch dispatch through
validated receipt, and teardown. Tail batches are measured, not
extrapolated. Journal writes and report generation are excluded.
The makespan therefore includes validation and reference overhead
under this warmed-pool policy, unlike tdse-tune compute time.
Clip startup and batch-request timeouts to remaining deadline; stop
admitting jobs when less than one second remains. Cleanup, process
launch and report writes can exceed the deadline. A timed-out or
incomplete batch is not eligible; retain raw reports and partial
results. Budget is not a hard process-tree termination guarantee.

Recommend lowest confirmed median makespan and smallest requested
CPU allocation achieving at least 95% of best measured rate.
Environment drift suppresses recommendations. No score, upload or
automatic configuration change. No ranked workload modifications.
This remains a synthetic diagnostic; real hardware calibration and
heterogeneous scientific-job validation are required.
