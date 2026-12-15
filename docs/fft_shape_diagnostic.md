# Stage 79: unranked FFT shape and installed-backend diagnostic

This is independent of the participant-pilot-v4 series and native size map.
It tests the existing pinned SciPy and NumPy APIs without installing a new
FFT implementation, altering OS settings, or registering results.

## Fixed cases

| Shape | Small | Large | Transform axes |
| --- | --- | --- | --- |
| Single 1D | 65536 | 1048576 | last axis |
| Batched 1D | 16 x 4096 | 64 x 16384 | last axis only |
| 2D | 256 x 256 | 1024 x 1024 | both axes |

Each tier has the same total number of complex128 elements for all shapes,
but different transform lengths and arithmetic costs. Compare backend and
worker scaling *within* each shape; do not infer equivalent FLOP counts
across shapes. Fixed PCG64 seed 401; backward normalization. SciPy accepts
explicit workers; NumPy uses its API default, not a verified one-thread
implementation. Both APIs may use PocketFFT-derived code, so this is an
installed-library/API comparison, not an independent FFT algorithm contest.
No new dependencies; existing lock unchanged.

One untimed warmup block then three measured blocks per fresh process;
eight round trips per block for small cases and four for large cases.
Two independently launched processes per setting, alternating order.
Allocation of FFT output is included, input generation and checks excluded.
Validate the final forward and inverse output of every block with
complex128/shape checks, relative roundtrip error, Parseval and independently
evaluated nonzero DFT bins (including sampled batch members). Tolerance
1e-10. These are not exhaustive per-bin or per-transform checks. Report the
six block times normalized per round trip, per-launch medians, and CPU
time divided by wall time. Short blocks may have coarse CPU-time resolution.

## Run

Use a reviewed clean checkout and the pinned Python 3.12 environment:

    uv run --locked --python 3.12 python scripts/diagnose_fft.py --commit REVIEWED_FULL_COMMIT --output-dir ../fft-map --budget 300

Add --tiers 1 for a smaller first diagnostic or increase --budget if any
points are incomplete. The time budget includes worker setup, validation,
and bookkeeping, with best-effort limits; OS/process cleanup may extend it.
Each shape gets a share of remaining time. Memory admission requires a
conservative estimate below half of current available RAM; skipped shapes
are not replaced with smaller ones. No scoring, automatic upload or package
installation is performed. JSON and HTML remain local.

SciPy is tested at the machine's feasible CPU grid (serial, maximum,
physical count, half, two, four, quarter where applicable). NumPy gets one
API-default setting. BLAS limits are separate and fixed to one; FFT workers
do not stand in for observed active threads. No auto-selected winner or
new ranking contract.

Each setting requires two valid independent launches, matching input,
library version and extension binary identity, before a median is reported.
Speedup is relative to SciPy workers=1 on the identical shape/input and
unchanged environment metadata. Binary digests identify the observed
extension files, not their compiler flags or all linked dependencies.

## Interpretation

A single 1D transform may fail to scale even on a multithread-capable
backend. Batched or 2D transforms offer independent transforms along
axes. Compare time and CPU equivalents together, and inspect launch
variability. If large batched and 2D cases remain near one CPU equivalent
at every requested count, a disabled worker implementation becomes a
stronger candidate explanation, but affinity, build and runtime constraints
still need inspection. In SciPy 1.15.3 the upstream Windows MinGW build
condition defines POCKETFFT_NO_MULTITHREADING; the runtime diagnostic
does not itself establish the exact compilation flags of a given wheel.

A follow-up should compare a genuinely distinct FFT implementation (e.g.
FFTW or a separately pinned oneMKL environment) on identical inputs,
after reviewing package licensing, installation, numerical checks and
thread control. Do not silently substitute that backend in the v4 series.
Real-machine acceptance is separate from CI.
