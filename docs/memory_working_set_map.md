# Stage 82: opt-in memory working-set map

The existing participant-pilot-v4 protocol, memory score, dependency lock and
server are unchanged. This is a separate local diagnostic of the effective
logical bandwidth of a repeated float64 two-pass triad using NumPy.

## Workload

Use three disjoint arrays, each with N=2^e elements, for total footprint
24 N bytes. Each iteration computes a = 3 c and then a = b + a. Logical
traffic is 40 N bytes per iteration (five array reads/writes of eight bytes
each). This is an operation-level byte count, not a hardware DRAM or cache
traffic counter. The existing worker performs first-touch initialization,
one validated warmup, resets the output to NaN, times the fixed iteration
count including executor dispatch and synchronization, and validates all
chunks. No accuracy or memory kernel changes.

Fixed iteration count per size: max(4, min(8192, ceil(2^28 / (40 N)))).
Small working sets therefore contain many repeated calls; this does not
eliminate Python/NumPy overhead. No machine-specific iteration adjustment.

| e | Total working-set capacity |
| --- | --- |
| 8 | 6 KiB |
| 10 | 24 KiB |
| 12 | 96 KiB |
| 14 | 384 KiB |
| 16 | 1.5 MiB |
| 18 | 6 MiB |
| 20 | 24 MiB |
| 21 | 48 MiB |
| 22 | 96 MiB |
| 23 | 192 MiB |
| 24 | 384 MiB |
| 25 | 768 MiB (extended) |
| 26 | 1.5 GiB (extended) |
| 27 | 3 GiB (extended) |

One worker below 6 MiB; from 6 MiB up, use the bounded feasible CPU grid
(1, maximum, physical count when applicable, half, 2, 4, quarter where
applicable). The total footprint is held fixed for all worker counts,
partitioned across independent slices. Per-worker footprint and cache
sharing consequently change; no NUMA placement or affinity is imposed.
The reported memory rate may exceed nominal DRAM bandwidth for cache-resident
data without any violation of physical limits. The measured curve cannot
uniquely identify cache boundaries or direct cache latency. That requires
a different controlled native microbenchmark, topology and counters.

Screen each candidate in a fresh process and confirm the serial baseline,
top two screening settings and smallest near-best screening setting with
three independent workers (alternating execution order). Use the median of
three valid rates only. Recommend the smallest confirmed worker count at
95% of the best confirmed rate, only when the selected grid and all
finalists completed. Preserve skips/timeouts and suppress recommendations
on environment/CPU scope drift. Report per-size raw trials, serial and best
confirmed rates and recommended counts. No extrapolation or aggregate
score across sizes. CI does not establish hardware performance.

## Run

In a reviewed clean checkout with the existing locked dependencies:

    uv run --locked --python 3.12 python scripts/characterize_memory.py --commit REVIEWED_FULL_COMMIT --output-dir ../memory-map --budget 900

For a smaller smoke-like diagnostic, select --exponents 12 18 22 24.
For the complete large working-set map use --extended --budget 1800.
Output must be a new directory outside the checkout. Each size shares
remaining time with unstarted sizes, and unused time rolls forward.
Memory admission uses half of currently available RAM, including a
per-worker allowance; this is not a peak-RSS guarantee. Extended sizes
may be skipped on memory-constrained systems. Per-worker timeout defaults
to 45 seconds. Overall budget is best effort, not a guaranteed completion
time or hard real-time deadline. No uploads, scores or system changes.
The HTML and authoritative JSON are generated locally.

## Next validation

Measure the same map on M4 Pro, M4, Xeon, 9800X3D and i9 systems under
controlled load, and repeat selected sizes. Compare the one-worker curve
and fixed-aggregate parallel scaling separately. Interpret any apparent
cache transitions against documented topology, without attributing them
to a specific cache level from this diagnostic alone. Independent native
pointer-chasing latency, hardware-counter-based traffic, NUMA placement
and sustained memory bandwidth remain optional follow-ups.
