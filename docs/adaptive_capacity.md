# Adaptive CPU capacity candidate

Goal: compare the achieved CPU capacity of machines ranging from low-core
laptops to many-core workstations, without the legacy 32-job ceiling.
Recalibrate all machines on the same new protocol. Do not migrate old
scores or combine measurements across scoring protocols.

The new command is a local, unscored candidate:

    uv run --locked --python 3.12 laserbench capacity --output-dir results/capacity-candidate

Use identical QD02 Quick fixed-input warm jobs (the EN02 engine) with one
native thread per job. Search feasible worker counts: 1, powers of two,
physical-core count when feasible, and the full CPU/memory admission limit.
Screen for five active seconds per count, probe adjacent midpoints around
the best two candidates, then measure the two finalists three times for
fifteen active seconds each. Select the larger median of the three valid
independent repeats. Record every trial, actual worker count, elapsed time,
completed jobs, validation reason and original EN02 report. The full
last batch is included; imports, pool startup, and journal I/O remain
outside the existing active batch-wall definition. No arbitrary fixed job
count is imposed. Invalid or capped trials do not become scores.

This is an estimate of best **observed** workload-specific throughput,
not proof of a global optimum. CPU affinity and conservative available
memory admission bound the search; memory-limited or restricted hosts
must be identified in the report. Windows processor groups and >64
logical CPU hosts require explicit native acceptance before claiming
full-machine coverage. Timing overshoot, startup cost, NUMA, heterogeneity,
thermal equilibrium and possible alternative scheduling need measurement.
Screening/confirmation budgets are candidates, subject to calibration.
No GPU performance or maximum native-threaded performance is implied.

Next: integrate into a new Standard suite and server scoring contract;
retain independent single-thread results and valid capacity results without
awarding scores for failed/incomplete metrics. Add native BLAS/FFT scaling
and explicitly separate CPU, memory and optional GPU workload metrics.
Rebuild the ranking reference using fresh measurements from all machines.
Do not modify the live ranking database or deploy this candidate before
review and cross-platform acceptance.
