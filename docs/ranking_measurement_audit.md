# Ranking measurement audit: initial findings

Stage 48 focuses on the fixed 25-metric suite rather than adding workloads.
The native search previously accepted observed thread-count mismatches
for GEMM/eigh, and did not check the explicit FFT worker request. Core
local eligibility and server eligibility also disagreed on pool
mismatch. Both now share a policy. The native NM04 case treats unrelated
loaded BLAS pools separately from explicit pocketfft workers; core
retains the all-pools one-requested-thread policy. Unknown observations
remain unknown, not failed controls or verified concurrency. The
per-sample timing range now matches the server's bounds. A regression
test mutates and rehashes a full synthetic archive to exercise ranking
projection, not just a local summary. No timed kernel, dimension,
precision, warmup schedule, or numerical threshold is changed.

Suite and native protocol revisions are bumped; a fresh measured
reference is required. API v2 and projection/storage shapes remain
unchanged; no old archive migration or new reference initialization.

Outstanding audit: process throughput exports aggregated job counts
rather than the full SQLite per-job evidence; archive consistency
does not independently revalidate every physical result. Inspect the
per-job and numerical validation contracts, memory admission and peak
RSS evidence, CPU scope on >64 logical CPUs, thermal/order drift,
adaptive search coverage and cross-run variation before ranking release.
CI checks correctness, not hardware performance. No main merge or live
deployment in this stage.
