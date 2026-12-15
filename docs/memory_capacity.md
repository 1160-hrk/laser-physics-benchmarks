# Aggregate memory bandwidth candidate

    uv run --locked --python 3.12 laserbench memory-capacity --profile standard --output-dir results/memory-standard
    uv run --locked --python 3.12 laserbench cpu-scope

Standard uses 2^24 float64 elements per array, three arrays (384 MiB),
and 32 iterations. Extended uses 2^26 elements, three arrays (1536 MiB),
and 16 iterations. Total workload size is fixed within a profile,
independent of workers. The two-pass NumPy triad performs a=3*c followed
by a=b+a on disjoint slices. Logical traffic is 40 bytes per element
per iteration (two reads/writes in the first pass, three in the second).
This is effective algorithmic bandwidth, not memory-controller traffic
or a manufacturer's DRAM specification. Cache effects, write allocation,
scheduling, and data placement can influence the measured rate.

Allocation, first touch, warmup and full-array min/max validation are
outside the timed region. Thread dispatch and completion are included.
The fixed inputs b=1.25 and c=2.5 give exact a=8.75. All elements must
pass validation. The memory admission rule preserves half of currently
available memory and includes a per-thread allowance. The fixed size is
never silently reduced. A skipped profile does not invalidate other
metrics. The search uses the same coarse grid and local refinement as
native capacity, followed by independent three-trial confirmation of
two finalists. All raw trials are retained.

CPU scope diagnostics report the observed process affinity count,
OS-reported CPU count, search limit, and Windows processor group sizes
where observable. Windows multi-group coverage is explicitly unverified:
this change does not expand affinity or assert that all processors are
used. First touch on executor threads is not a NUMA placement guarantee.
Real multi-socket/processor-group tests, memory saturation calibration,
and process isolation/hard timeout for the memory trial are pending.
No new scoring, ranking registration or production deployment is enabled.
