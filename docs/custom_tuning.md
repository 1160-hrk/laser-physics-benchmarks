# Custom-size compute tuning (local, unscored)

Use synthetic inputs of a user-selected size to test the actual machine,
without changing any official benchmark profile or ranking score.

    uv run --locked --python 3.12 laserbench custom-tune --case NM01 --n 3072 --output-dir ../tune-gemm
    uv run --locked --python 3.12 laserbench custom-tune --case NM02 --n 2500 --output-dir ../tune-eigh
    uv run --locked --python 3.12 laserbench custom-tune --case NM04 --n 131072 --side 768 --output-dir ../tune-fft

NM01 and NM02 are square complex128 matrix multiplication and full
Hermitian eigensystems; NM04 is the existing combined 1D and square
2D FFT round-trip workload (n is 1D length, side is 2D side length).
Not a standalone 1D-only FFT, real-data replay, rectangular GEMM or
arbitrary user code. Input sizes are bounded, memory admission uses the
existing half-available-RAM rule and conservative workload estimates.
Each subprocess is timed out separately; the entire search has no
fixed total runtime. No silent reduction in problem size. Use small
dimensions first if uncertain. A 32768-dimensional dense problem can
be very expensive or unavailable; the upper input bound is not a
performance or memory guarantee.

Screen the initial CPU grid and refine adjacent promising settings.
Confirm one requested thread plus up to two strongest screen settings
with three fresh workers, alternating order. Each trial performs one
warmup and one validated compute measurement. Report the fastest
confirmed median and smallest confirmed setting with at least 95%
of that rate. Numerical checks and precision are inherited unchanged;
observed BLAS pool mismatch excludes matrix trials and FFT worker
argument is checked. Unknown effective concurrency is not assumed to
be a verified thread limit. Environment drift suppresses recommendations.

Results have the distinct custom profile and timed-scope identity,
never accepted as a fixed suite or sent to the ranking server. The
JSON report and raw trials stay local. No dependency or global setting
changes. Size-specific recommendations describe the synthetic workload,
not a proof of best settings for different input structure, solvers or
libraries. Mixed process/thread tuning, actual job counts, custom TDSE
and user-provided workloads are future extensions. No participant GUI
integration in this stage.
