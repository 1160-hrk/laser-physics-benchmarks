# Memory hierarchy diagnostic (unscored)

Run from the reviewed source checkout with the locked Python environment:

    uv run --locked --python 3.12 laserbench memory-hierarchy --output-dir ../memory-hierarchy-test

This diagnostic does not alter the 25 ranked measurements or require
a compiler for the ordinary suite. If a supported local compiler is
available, compile the reviewed native/memory_chase.c once into a
temporary executable. No downloaded compiler, privilege escalation,
affinity change or system configuration change. The compiler family,
flags and source/binary SHA-256 are recorded; exact compiler version
and microarchitecture-specific optimization are not standardized.
Select --compiler explicitly if needed (cl in an initialized MSVC
developer shell, or cc/clang/gcc). Missing compiler yields a partial
diagnostic, not a zero latency or an automatic installation.

## Dependent-load latency

Fixed randomized circular permutations of uint32 indices, 4 KiB
through 512 MiB, deterministic xorshift32 seed and Fisher-Yates shuffle
with index zero fixed at the start. Each load determines the next
address. Three timed chains of 2^22+137 loads, after 2^18+31 untimed
loads. Start at index zero each time, validate every final index against
the corresponding position in the original permutation, including
warmup. Odd load counts prevent the trivial full-cycle endpoint for
power-of-two sizes. Report median wall ns/load. Use a conservative
2*working set + 64 MiB allocation estimate and half-available-RAM
admission; timeouts/skips remain explicit. The native smoke test
independently reconstructs the expected permutation in Python.

This measures the latency of a particular dependent-load loop,
including address calculation, TLB effects and scheduling. It is not
a direct DRAM timing, does not isolate a specific cache level and
does not measure memory-level parallelism. Fixed work-set limits may
not exceed the last-level cache of a large server. No CPU pinning;
hybrid-core placement and migration remain uncontrolled.

## Working-set bandwidth

Use the existing isolated single-worker two-pass float64 triad.
Three separate trials per fixed footprint (384 KiB to 1536 MiB);
at least 1 GiB logical traffic per trial, rounded up to whole passes.
Record raw validations, median logical bytes/s and all failures.
For small arrays Python dispatch/ufunc overhead contributes to the
observed rate. This complements, not replaces, the existing aggregate
Standard and Extended bandwidth metrics; no physical DRAM byte count.

## Topology versus placement

Linux sysfs reports cache-sharing groups and NUMA node CPU counts
(intersected with observable process affinity) and node memory.
macOS records available cache-size sysctls, not inferred per-cluster
topology. Windows records processor groups only. Unknown values stay
null. These are OS-visible topology descriptions, not memory residency
or verification of local/remote NUMA access. No cross-node performance
claim is made. A later diagnostic must explicitly bind workers and
verify page placement before attributing local/remote latency or
bandwidth. Retain the curves as local calibration evidence only.
