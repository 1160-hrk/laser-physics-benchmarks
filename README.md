# Laser Physics Benchmarks

Reproducible scientific computing benchmarks for laser physics, nonlinear optics, molecular spectroscopy, and quantum chemistry.

## Status

Development preview: CPU benchmarks, real-machine calibration and local ranking tools. The runner, numerical kernels, quantum dynamics, optical propagation and parametric-optics smoke tests passed three-OS CI. Laser-dynamics smoke tests also passed three-OS CI. The two optional chemistry cases also passed their three-OS CI matrix. PS01 and EN01 also passed six-job CI. Provisional comparison and reporting passed all six CI jobs; no official hardware scores yet. See [quantum dynamics](docs/quantum_dynamics.md), [optical propagation](docs/optical_propagation.md), [parametric optics](docs/parametric_optics.md) and [laser dynamics](docs/laser_dynamics.md). See [quantum chemistry](docs/quantum_chemistry.md), [runner instructions](docs/runner.md) and [kernel definitions](docs/numerical_kernels.md).

## Run the benchmark

From a clean Git checkout of the same reviewed commit, with Git and uv installed:

    uv run --locked --python 3.12 python scripts/first_run.py

The same command works in macOS/Linux terminals and Windows PowerShell. It prepares the locked Python environment, checks the checkout, runs Standard and writes an offline results index. Use `--setup-only` to check installation without measuring; use `--open` to open the local index after the run. See [first-run instructions](docs/first_run.md) and the [participant quick start](docs/local_preview.md). The original `uv run --locked laserbench benchmark` remains available.

Standard is the default. Quick and Extended are selected with `--profile quick` or `--profile extended`; optional PySCF cases with `--chemistry` after installing the chemistry extra. Long endurance is a separate opt-in command:

    uv run --locked laserbench endurance --benchmark QD02 --profile standard --engine warm --workers 8 --hours 8 --timeout 1800 --output results/endurance-8h.json

See [user benchmark instructions](docs/benchmark_suite.md) for modes, local HTML and ZIP results, worker selection, and shorter endurance checks. Standard additionally measures native threading for three representative kernels and produces a workload-specific operating guide (guidance.html). No automatic uploads or official scores.

## Goals

- Compare macOS, Windows, Linux and WSL2 on realistic research workloads.
- Measure single-job latency, parallel parameter-sweep throughput, memory constraints and sustained performance separately.
- Benchmark quantum dynamics, optimal control, soliton propagation, OPA/OPO, laser dynamics, quantum chemistry and numerical kernels.
- Require numerical and physical correctness before scoring performance.
- Support future laboratory organization ownership without depending on personal accounts or unpublished research inputs.

## Project documents

- [Specification](SPECIFICATION.md)
- [Roadmap](ROADMAP.md)
- [Benchmark protocol](docs/benchmark_protocol.md)
- [Scientific validation](docs/validation.md)
- [Design decisions](DECISIONS.md)
- [Contributor and agent instructions](AGENTS.md)

## Infrastructure smoke test

With Python 3.12 in an isolated environment:

```bash
python -m pip install -e .
laserbench run --profile smoke
```

This checks installation and result recording, not CPU performance. For candidate raw timings use `laserbench run --profile quick --category numerical-kernels`.

## Parallel performance

[Persistent-worker sweeps (PS02)](docs/warm_sweeps.md) add warm QD01 and QD02 workloads without altering the original PS01 cold-start protocol.

See [parallel sweeps and endurance](docs/parallel.md) for independent jobs, memory admission, checkpoint and resume commands. Results are local calibration data, not official scores.

## Compare results

See [comparison and reports](docs/comparison.md) and [offline HTML visualization](docs/report_visualization.md). Use `laserbench compare results/mac.json results/windows.json --output results/comparison.json`, then `laserbench report results/comparison.json --format html --output results/comparison.html`. Indices are provisional until release calibration.

## Local leaderboard

See [leaderboard instructions](docs/leaderboard.md) for the provisional ranking store and read-only local browser dashboard. No public upload or official scoring is enabled. Keep benchmark bundles and ranking databases local.

## Release review

See [release review](docs/release_review.md) for versioned result structures, catalog hashes and local recorded-data audits, and the [release and laboratory adoption checklist](docs/release_checklist.md) for current evidence and outstanding gates. These checks do not issue official scores or establish independently authenticated provenance.

## Chemistry diagnostics

Use [instrumented chemistry runs](docs/chemistry_diagnostics.md) to investigate HF/DFT/MP2 phase costs and BLAS metadata separately from benchmark timings.

## Extended core workloads

See [extended CPU calibration](docs/extended.md) for the 16 larger non-chemistry cases, fixed memory estimates, and opt-in real-machine validation commands. Extended chemistry is deliberately deferred pending the memory-path investigation. These are unscored candidates, not a frozen release profile.

## Real-machine calibration

See [the calibration procedure](docs/calibration.md) and the local bundle helper `scripts/calibrate.py`. Run only from the verified clean checkout with a committed `uv.lock`. No official hardware scores yet.

## Initial target

Compare a 14-core M4 Pro MacBook Pro with an older Windows desktop, using validated identical workloads. The first release will focus on CPU reference implementations. Optional chemistry is available via the chemistry extra; optimized backends will follow without making them prerequisites for basic benchmarks.

Results remain local by default. Public release and organization migration require maintainer approval.
