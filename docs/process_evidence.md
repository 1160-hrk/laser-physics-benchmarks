# Fixed QD02 process-capacity evidence

Suite revision 4 retains the timed workload and search schedule. Capacity
revision 2 requests per-job evidence from the existing transactional
SQLite journal after all timing is finished. Only a complete uncapped
single-segment trial can qualify. Export each contiguous full batch's
wall duration and each job's compute/wall time, numerical state and norm
error, reported pool counts and observation thread request. Verify source
case identity, solver success, numerical threshold, individual timings
and execution policy before export. The existing full warmup results
must also pass the same numerical and execution gates. Keep complete
worker results and failure details locally in SQLite.

The shared capacity metric checks evidence structure and replays the
batch stopping rule, full-batch job counts, sum of durations, per-job
reported errors and time bounds, warmups, and per-trial RAM admission.
Only recomputed rate from a complete evidence record is eligible;
summary claims alone cannot qualify. The server also checks trial CPU
scope. These are consistency checks of self-reported evidence, not a
recomputation of wavefunctions or authenticated clocks.

No fixed job count is imposed on measurement. Export bounds are
100000 jobs and 5 MiB compact evidence per trial, plus a conservative
7 MiB trial report bound; over-limit evidence is explicitly unavailable,
never truncated to a shorter measured run. Compact JSON is used only for
evidence-enabled parallel reports. Existing archive-level limits still
apply. Very high throughput may exceed these bounds and require a
future revised evidence transport; do not silently lower the workload
or count. No rank or live deployment; fresh reference required.
