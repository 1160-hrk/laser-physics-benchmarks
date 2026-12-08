# Infrastructure preview

Stage 6 adds three candidate laser-dynamics cases to the five numerical kernels, three quantum-dynamics cases, two optical-propagation cases and three parametric-optics cases; SM01 remains an unscored integer smoke case. Quick and standard profiles contain candidate numerical kernels, quantum dynamics, optical propagation, parametric optics and laser dynamics; extended is not yet implemented. Install with `uv sync` (lock generation pending) or in a Python 3.12 virtual environment with `python -m pip install -e .`.

    uv run laserbench list
    uv run laserbench info
    uv run laserbench run --profile smoke
    uv run laserbench run --case SM01 --threads 1 --repeats 3 --output results/smoke.json

The runner isolates each case in a subprocess, applies native-thread environment settings before numerical imports, separates setup, compute and validation, and saves JSON atomically. Warm-up runs are validated but not timed. Timeout applies to the whole worker. Stage 2 adds a conservative memory admission guard (half of available RAM), threadpoolctl limits and sanitized pool metadata for numerical cases, explicit FFT worker counts, and Windows peak working set when available. These are not guarantees of actual utilization or maximum memory use. Full environment locking, formal result schema, resumable runs, parallel sweeps and official scores remain pending. RAM measurements are OS-specific (WSL reports guest memory). Peak RSS is process-lifetime high water mark, including setup and validation; it is not a compute-only or process-tree metric.

The automated tests exercise runner logic and CLI; GitHub Actions runs them on three OS families. Actual Apple Silicon and Windows desktop measurements are separate. Smoke results are never performance scores; numerical kernel definitions are in [numerical_kernels.md](numerical_kernels.md).
