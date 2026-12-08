# Parallel sweeps and endurance (calibration preview)

PS01 and EN01 are separate workload families, not single-job latency cases. All are unscored until the release and real-machine calibration.

    laserbench sweep --benchmark QD01 --profile quick --workers 1,2,4,8,auto
    laserbench sweep --benchmark QD01 --profile standard --workers 1,2,4,8,auto --output results/sweep.json
    laserbench endurance --benchmark QD01 --profile standard --workers auto --hours 8 --output results/endurance.json
    laserbench endurance --benchmark QD01 --profile standard --workers auto --hours 8 --output results/endurance.json --resume

## PS01
Fixed independent QD01 TDSE jobs: smoke 4, quick 32, standard 64. Index i=0..63 sets diagonal bandwidth to 1+0.25*(i mod 8), duration to base duration*(0.8+0.05*floor(i/8)). Case parameters and input digest are recorded for every job. Use exactly the same variant set for every worker configuration. No adaptive workload sizing. Each job runs in a fresh subprocess, one repetition, one requested native thread, no warm-up, with the normal numerical validation gate. Each worker configuration is sequentially evaluated; inside each batch, parent threads launch independent numerical processes. The next batch starts after all current jobs finish. This intentional batch barrier is a defined workload, not an optimized persistent worker pool. Very small jobs are dominated by startup overhead; use standard for meaningful calibration.

Admission limits workers to available logical CPUs (affinity if available), number of jobs and half of available memory divided by estimated case memory plus 384 MiB per process. Record requested and actual worker counts; capped configurations cannot stand in for uncapped ones. Memory estimates are not guarantees; individual worker guards still apply. A configuration stops on a batch containing invalid/error/skipped/timeout results, retaining them. No silent retry. No nested native parallelism requested.

Throughput = validated completed jobs / sum of batch wall times, including task submission, subprocess startup, preparation, computation, validation and teardown. Excludes inter-batch checkpoint writes, initial environment capture and output rendering; record as cold-job-batch-wall-v1 rather than whole-command time. Batch barriers count. Report per-job median wall latency separately. All jobs must pass before an uninterrupted uncapped sweep is eligible for future scoring.

## EN01
Repeat the chosen existing non-smoke workload (or smoke for testing) with one native thread per fresh job. One requested worker configuration per invocation. Budget is cumulative measured batch wall time (hours); stop launching new batches when it is reached. An in-flight batch may exceed the budget by up to the individual worker timeout plus launch/cleanup overhead. Short jobs may be startup-dominated. Validated jobs per second and up to 20 successive grouped throughput windows are exported; exact batch records are retained in the journal. Does not measure electrical power, temperature or throttling directly. No unattended external uploads.

## Checkpoint and resume
JSON summary plus adjacent .json.sqlite3 journal. SQLite commits each completed batch atomically with its job IDs, raw results and elapsed time. A single exclusive lock prevents two writers; if a process crashes, confirm it is no longer running before removing the stale .lock file. Ctrl-C requests a graceful stop after the current batch; a second Ctrl-C is not a forced kill. A hard kill may leave in-flight child processes running and lose the current uncommitted batch, which is rerun on resume. Check for orphaned workers before resuming a hard-killed run. Previously committed jobs are never duplicated. A resumed run must use the same environment metadata, case, target, worker options and timeout. Metadata is not a unique hardware identity; resume only on the original PC. A crashed or resumed configuration is marked ineligible for uninterrupted scoring; its elapsed time excludes uncommitted work and downtime. Failed jobs are not retried in the same journal; use a new run to retry. Raw job rows remain in the journal, not the summary. Both files are local-only by default under results/. No full process-tree RAM or energy monitoring yet.

The checkpoint schema is preliminary and distinct from normal single-run JSON. The next stage will add comparison/reporting. Neither batch throughput nor CI timing is an official hardware score.

For the separate persistent-worker PS02 protocol, see [warm sweeps](warm_sweeps.md). Existing PS01 and EN01 results retain their original identity.

For persistent-worker endurance with batch-boundary resource observations, see [EN02](warm_endurance.md).
