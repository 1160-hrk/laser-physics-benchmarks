# Native-thread capacity candidate

The local unscored command measures NM01 complex GEMM, NM02 Hermitian
eigendecomposition and NM04 FFT at workload-specific thread settings:

    uv run --locked --python 3.12 laserbench native-capacity --profile standard --output-dir results/native-standard

The optional extended profile uses the existing fixed Extended sizes.
Standard and Extended are separate metrics: do not compare timings across
sizes or silently substitute a smaller workload when memory is insufficient.

For each case, search 1, powers of two, physical CPU count if feasible,
and the available CPU limit. Screen each setting using a warmup plus one
timed validated computation in an isolated worker. Refine around the two
fastest screen settings; confirm both finalists using three independent
worker launches, each with a warmup and one timed calculation. Alternate
finalist order between confirmation rounds. Select the lower median of
the three valid confirmation times. Retain every raw trial, even failures.
A case with no fully valid confirmation is unavailable, not zero or a
fabricated measurement; other cases can still complete.

Requested threads are not necessarily actual active threads. BLAS/LAPACK
runtime pool metadata is recorded when available, but does not prove active
thread usage. SciPy pocketfft explicitly receives the requested worker count;
BLAS pool metadata is not evidence of FFT concurrency. OS affinity,
processor groups, library caps, hybrid CPUs, thermal state and memory
bandwidth can constrain results. This is the best observed time among
tested settings, not a proof of a global optimum. Extended sizes may
better exercise many-core CPUs but must be calibrated on actual machines.
Do not combine native and process scores before defining weights and a
fresh reference series. The current candidate is not integrated with
ranking, the guided launcher or a final Standard suite.

Next: define a new combined result and validation contract, add memory
bandwidth coverage, review platform CPU limits (including Windows processor
groups), and calibrate run time and repeatability on real systems.
