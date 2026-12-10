# Agent and contributor instructions

## Mission
Maintain a reproducible scientific-computing benchmark suite for laser physics, molecular spectroscopy, nonlinear optics, laser dynamics, and quantum chemistry. Correctness precedes speed.

## Current release priority (maintainer direction, 2026-12-11)

Deliver the [lab participant MVP](docs/lab_participant_mvp.md) before expanding the research advisor. The ordinary participant downloads a platform ZIP, extracts it, double-clicks a launcher, and obtains a scientifically valid capability report, practical measured execution recommendations and access to the lab leaderboard after roughly ten minutes of measurement. Prioritize measured end-to-end runtime, correctness, reproducibility and clean-machine installation. No arbitrary-size tuning, long endurance, GPU, NUMA or additional solver families are required for this release. Existing advanced diagnostics remain opt-in. Do not silently alter a ranking contract or use old measurements to initialize the new series.

## Workflow
- Read SPECIFICATION.md, ROADMAP.md, docs/benchmark_protocol.md, docs/validation.md and DECISIONS.md before changes.
- Work on focused feature branches. Keep main releasable; open a pull request, report tests actually run and obtain maintainer review before merging. Do not claim an unexecuted test passed.
- Use English for source, public documentation and issue/PR titles. Keep scientific formulas, units, assumptions, references and limitations explicit.
- Keep benchmark cases self-contained, synthetic or publicly reproducible. Do not import unpublished lab data, proprietary code, credentials, personal paths or hostnames. Review license compatibility before adding dependencies or external code.
- Do not change an existing case's inputs, algorithm, precision, stopping rules, timed scope or validation thresholds silently. Assign a new case revision and document the change. Do not compare scores across incompatible revisions.
- Prefer Python reference implementations using NumPy/SciPy; optional backends must implement the same benchmark contract and validate against reference outputs. Separate implementation and hardware comparisons.
- Explicitly control native library threads and worker processes. Avoid implicit oversubscription. Use portable process spawning and guard entry points.
- Make runs deterministic where practical; stochastic models must use specified initial conditions and validation metrics, not exact trajectory equality when physically inappropriate.
- Include unit tests, analytical or independent numerical validation, and cross-platform smoke tests. CI checks correctness, never establishes hardware scores.
- Store machine-generated results locally by default; only curated, sanitized submissions are committed. Never collect usernames, IP addresses, device serials or absolute paths in exported reports.
- Do not make unrelated changes. Report assumptions, numerical failures, missing capabilities, and unresolved issues explicitly.
- Avoid owner-specific URLs, credentials, and dependencies on personal repositories; preserve portability to a GitHub organization.
