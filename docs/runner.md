# Infrastructure preview

Stage 1 implements a dependency-free Python 3.12 runner and an unscored integer smoke case SM01. No scientific performance workloads yet; quick/standard/extended deliberately reject empty selections. Install with `uv sync` (lock generation pending) or in a Python 3.12 virtual environment with `python -m pip install .`.

    uv run laserbench list
    uv run laserbench info
    uv run laserbench run --profile smoke
    uv run laserbench run --case SM01 --threads 1 --repeats 3 --output results/smoke.json

The runner isolates each case in a subprocess, applies native-thread environment settings before numerical imports, separates setup, compute and validation, and saves JSON atomically. Warm-up runs are validated but not timed. Timeout applies to the whole worker. This preview does not claim native thread enforcement/inspection, memory admission control, resumable runs, BLAS/FFT provenance, Windows RSS, parallel sweeps, or scientific performance scores. Add those with the applicable workload stages. RAM measurements are OS-specific (WSL reports guest memory). Peak RSS is process-lifetime high water mark, including setup and validation; it is not a compute-only or process-tree metric.

The automated tests exercise runner logic and CLI; GitHub Actions runs them on three OS families. Actual Apple Silicon and Windows desktop measurements are separate. The smoke test is only infrastructure validation.
