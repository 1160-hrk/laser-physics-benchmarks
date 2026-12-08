# Infrastructure preview

Stage 7 adds two optional quantum-chemistry workloads (RHF/RKS and MP2) to the 16 existing candidate cases; SM01 remains an unscored integer smoke case. Quick and standard profiles contain candidate numerical kernels, quantum dynamics, optical propagation, parametric optics, laser dynamics and optional quantum chemistry; extended is not yet implemented. Install with `uv sync --locked` (after locked CI verification) or in a Python 3.12 virtual environment with `python -m pip install -e .`.

    uv run laserbench list
    uv run laserbench info
    uv run laserbench run --profile smoke
    uv run laserbench run --case SM01 --threads 1 --repeats 3 --output results/smoke.json

With optional chemistry absent, the mixed suite reports CH cases as skipped without failing the other workloads; a chemistry-only invocation with no runnable cases exits 2. See [quantum chemistry](quantum_chemistry.md). The runner isolates each case in a subprocess, applies native-thread environment settings before numerical imports, separates setup, compute and validation, and saves JSON atomically. Warm-up runs are validated but not timed. Timeout applies to the whole worker. Stage 2 adds a conservative memory admission guard (half of available RAM), threadpoolctl limits and sanitized pool metadata for numerical cases, explicit FFT worker counts, and Windows peak working set when available. These are not guarantees of actual utilization or maximum memory use. Stage 8 adds [parallel sweeps and endurance](parallel.md) with transactional checkpoints and resume. Stage 9 adds [comparison and reporting](comparison.md) for provisional latency and throughput indices. Stage 10 prepares [real-machine calibration](calibration.md) and the committed dependency lock and verification workflow. Formal result schema, frozen reference and official scores remain pending. RAM measurements are OS-specific (WSL reports guest memory). Peak RSS is process-lifetime high water mark, including setup and validation; it is not a compute-only or process-tree metric.

The automated tests exercise runner logic and CLI; GitHub Actions runs them on three OS families. Actual Apple Silicon and Windows desktop measurements are separate. Smoke results are never performance scores; numerical kernel definitions are in [numerical_kernels.md](numerical_kernels.md).
