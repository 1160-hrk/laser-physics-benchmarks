# Large homogeneous batch forecasting (unscored)

    uv run --locked --python 3.12 laserbench custom-forecast --case NM01 --n 768 --jobs 10000 --output-dir ../forecast

Supports the existing synthetic custom GEMM, full Hermitian eigensystem
and combined FFT kernels. Target counts 257..1 billion; use exact
custom-batch for smaller counts. Never run the full target batch.
Process count is constrained by CPU, memory and floor(target/5).
For each candidate with p processes and target J, fit using two full
batches and exactly J mod p tail jobs. Screen once, select pure-axis
and mixed finalists, then fit from three independent fresh pools.
Median startup, shutdown, full-batch time, and tail time give

    predicted time = startup + floor(J/p)*full_batch + tail + shutdown

Use a separate pool with four full batches and the same tail to check
the model, without reusing its data for fitting. Reject a recommendation
if either observed holdout makespan or median full-batch duration differs
from prediction by more than 20% of its observed value. This threshold
is a provisional heuristic, not statistical significance. Retain
rejected forecasts and all raw validated trial evidence. Suppress
recommendations if environment metadata changes.

Report fastest eligible prediction and smallest requested CPU allocation
within 95% of that predicted rate. Report range across three individual
fit predictions separately from the independent short holdout error.
Neither is a confidence interval for the target runtime. Do not assume
thermal stability, stable job durations, or valid extrapolation to another
size or tail count. Journal I/O is excluded under the same warmed-pool
timing policy as custom-batch.

Each pool executes at most 5*p jobs, with bounded worker requests and
memory checks. A high-core machine or expensive workload can still
require substantial calibration time; no hard total time cap. This is
not a scheduling service or predictor for arbitrary research inputs.
No change to ranked metrics, fixed cases, dependencies, or uploads.
