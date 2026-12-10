# Budget-aware joint TDSE tuning (local and unscored)

    uv run --locked --python 3.12 laserbench tdse-tune --n 1024 --bandwidth 60 --duration 40 --budget 600 --output-dir ../tdse-joint

Use either existing custom TDSE model (noncommuting by default), with
unchanged solver tolerances, numerical validation and reference criteria.
Select compute time or setup plus compute time as the objective. Search
methods and requested native thread counts jointly. Initial grid includes
one, powers of two, physical count when available and full available
CPU count; visit all methods at each thread count. Refine the grid near
the strongest settings for each method. Each screen is one validated
warmed calculation. Preserve the best screen of every successful method
and the overall best two settings for independent confirmation.

A user-selected budget in seconds controls admission of new workers.
Screening is limited to the first half of the budget, with a per-screen
timeout; every later worker timeout is clipped to remaining time.
Confirmation completes three independent warmed workers per finalist
before moving on, fastest screens first. This ordering can introduce
thermal/order bias. No screening value enters the recommendation.
Incomplete or failed confirmations are excluded. A valid partial result
is explicitly labeled; an unavailable result is not a zero score.
Report the best confirmed setting and the smallest requested thread
count within 95% of the best confirmed rate. Suppress recommendations
when environment metadata changes.

The deadline is not a strict total process-tree timeout: spawn,
cleanup, metadata and report writes can overshoot. Reference validation
and warmup consume the worker budget even though they are outside
compute timing. A small budget can leave some methods or threads
untested. No hardware performance claim from CI. This stage optimizes
one calculation only; mixed process/thread TDSE sweeps and adaptive
tolerance selection remain separate work. No ranking or server changes.
