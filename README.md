# Laser Physics Benchmarks

Reproducible scientific computing benchmarks for laser physics, nonlinear optics, molecular spectroscopy, and quantum chemistry.

## Status and current release target

Development preview. The first lab release targets the twelve-metric participant v3 benchmark, with an approximately ten-minute measurement and local report after environment setup. It covers scientific computation, native parallel kernels, independent-job process throughput, and memory bandwidth. Measured recommendations are workload-specific. Numerical validation precedes scoring.

The short participant pipeline, new ranking series, private distribution builder and offline evidence review are implemented as development candidates. Physical v3 calibration, reviewed reference selection, clean-machine distribution checks and actual lab-network acceptance remain required. No official hardware scores or public participant ZIP release yet.

See the [lab participant MVP](docs/lab_participant_mvp.md), [measurement contract](docs/participant_pilot.md) and [ranking and distribution](docs/participant_ranking.md).

## Intended participant workflow

Download the administrator-provided platform ZIP, extract the entire archive, and double-click Start LaserBench. Initial environment provisioning is automated and timed separately. The measurement and local report are available without a ranking-server connection once dependencies are provisioned. Review the report, then optionally submit to the configured lab ranking service. View Rankings and Register Saved Results do not require remeasurement.

The private platform ZIPs are not yet accepted for release. Do not bypass operating-system security warnings or use an unreviewed measurement commit.

## Developer and calibration commands

From a clean, reviewed Git checkout with Git and uv installed:

    uv run --locked --python 3.12 laserbench participant-pilot --output-dir ../participant-pilot

For repeated physical calibration, use the pinned command in [participant_pilot.md](docs/participant_pilot.md). Retain the evidence ZIP and its digest privately. The offline audit uses the saved evidence without rerunning computation.

The earlier comprehensive CPU suite is an optional developer tool, not the default participant workflow:

    uv run --locked --python 3.12 python scripts/first_run.py

See [first-run instructions](docs/first_run.md) and [benchmark suite instructions](docs/benchmark_suite.md) for Quick, Standard, Extended, optional chemistry and endurance. Historical scores and measurement archives are not eligible for the fresh participant series.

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
