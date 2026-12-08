# PS02: persistent-worker parameter sweeps

Stage 10 follow-up. The existing PS01 cold-process and EN01 endurance protocols remain unchanged. PS02 uses the same deterministic independent TDSE model and validation, but starts one reusable subprocess per worker, loads numerical libraries and runs one validated base-case warm-up per process before measured batches. The warm-up results and startup times are recorded in each segment's admission metadata, not counted as jobs.

    laserbench sweep --benchmark QD01 --profile standard --engine warm --workers 1,2,4,8,auto
    laserbench sweep --benchmark QD02 --profile standard --engine warm --workers 1,2,4,8,auto --timeout 1800

QD01 keeps the PS01 input scheme unchanged. QD02 uses base bandwidth multiplied by 0.9+0.025*(i mod 8), and base duration multiplied by 0.8+0.05*floor(i/8). The dimension and numerical tolerances are unchanged. Each variant has its own input digest. The solver retains no state from the previous job. Each process is requested to use one native thread before numerical imports, and threadpoolctl limits are applied for its lifetime. Unobservable native thread pools remain an uncertainty.

PS02 measures the sum of batch wall times after all workers have warmed up; dispatch, preparation, numerical integration, validation and return of results count. Startup, warm-up, inter-batch journaling and final teardown do not count. Batch barriers are deliberately unchanged to isolate the effect of reusable processes; uneven job costs and a short last batch still affect efficiency. This is not a fully asynchronous or distributed scheduler.

Each job has a response timeout. On timeout or invalid protocol the affected process is terminated and no retry is attempted; the current batch is retained and the configuration stops. Startup failures are recorded separately. A failed startup may be retried by resuming; such a multi-segment run is ineligible for comparison indices. The same SQLite journal, Ctrl-C batch-boundary stop and resume rules apply. Resuming requires the same manifest, including engine; warm-up is repeated for a new segment. Results with interruptions, capped worker count or failed jobs are not eligible for provisional indices. Per-worker RSS is a process lifetime high-water mark, not aggregate memory use.

PS01 and PS02 have separate IDs and timing scopes. They must not be combined into a single relative score; report comparisons refuse mismatched identities. Direct cold/warm throughput ratios on the same machine can be diagnostic only. EN01 remains cold-process only in this change. No official score or real-machine PS02 result is claimed until measured.

Initial calibration should repeat PS02 on both computers using the same commit and worker settings. QD02 Standard is deliberately much more compute-intensive than QD01; use Quick first to check runtime and validation. The variant set must not change between machines. Actual RAM, wall power and sustained performance remain separate measurements.

The separate [EN02 endurance protocol](warm_endurance.md) uses the same worker lifecycle but repeats a fixed base case rather than sweep variants.
