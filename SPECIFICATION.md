# Laser Physics Benchmarks — specification

Status: development preview; implemented CPU workloads and preliminary real-machine calibration, no frozen official scoring release. Specification revision: 0.1.

## Purpose
Compare actual scientific workloads on personal and laboratory computers; evaluate algorithm/backend optimizations; assess dedicated parameter-sweep nodes. The first comparison is a 14-core Apple M4 Pro MacBook Pro versus an older Windows desktop. Neither is assumed faster until measured.

## Current participant release objective

The first usable lab release is governed by [Lab participant MVP](docs/lab_participant_mvp.md). Target approximately ten minutes from START to local capability and operating-guidance results on ordinary lab computers (initial setup/download reported separately), followed by explicit submission and the lab ranking view. Provide extract-and-double-click distribution on macOS and Windows without requiring preinstalled Python, Git or terminal commands. This is a runtime target requiring calibration, not an already demonstrated duration or a hard guarantee. The full adaptive suite and custom tuning diagnostics are not mandatory participant workloads.

## Supported environments
Initial target: native macOS arm64, native Windows x86-64, Linux x86-64 (including WSL2 as a separately labeled environment). Use Python 3.12 initially, isolated uv environments, committed dependency lock, double precision (float64/complex128). Record actual library/BLAS/FFT versions and architecture. Quantum chemistry is an optional extra; unsupported dependencies must yield a clear skip, never a zero score. GPU and C++ backends follow the CPU reference implementation. No required proprietary software.

## Workload catalog
The catalog includes implemented CPU reference workloads (QD01–03, NL01–02, OP01–03, LS01–03, NM01–05), optional CH01–02 and PS01/PS02/EN01/EN02. QD04, QC01 and CH03 remain planned. See ROADMAP.md for calibration and validation status.

| ID | Workload | Algorithm / workload characteristic |
| --- | --- | --- |
| QD01 | Driven multilevel TDSE | sparse Hamiltonian, explicit adaptive integration |
| QD02 | Multiscale driven dynamics | real/imaginary split, sparse-Jacobian Radau |
| QD03 | Lindblad density-matrix evolution | matrix-free commutator and dissipators |
| QD04 | Synthetic CO2-like rovibrational ladder | selection rules, sparse time-dependent Hamiltonian |
| QC01 | Quantum optimal control | forward/adjoint propagation, GRAPE gradient |
| NL01 | Fundamental soliton | symmetric split-step Fourier method |
| NL02 | Generalized NLSE | higher dispersion, Raman response, self-steepening; RK4IP |
| OP01 | Three-wave mixing | coupled amplitudes, pump depletion |
| OP02 | Pulsed OPA | dispersion, walk-off, nonlinear propagation |
| OP03 | Synchronously pumped OPO | cavity round-trip map with loss, injection and detuning |
| LS01 | Laser rate equations | relaxation oscillations and Q-switching |
| LS02 | Passive mode locking | cavity map, saturable absorber, gain saturation |
| LS03 | Mode-locking build-up | deterministic seeded noise, dynamic gain/absorber recovery |
| CH01 | RHF and DFT | PySCF, fixed molecular geometries and basis |
| CH02 | MP2 | PySCF, fixed molecular geometry and basis |
| CH03 | CCSD(T) | optional extended profile, memory guard |
| NM01 | Complex dense matrix product | BLAS |
| NM02 | Hermitian eigensystem | LAPACK |
| NM03 | Sparse matrix-vector product | CSR |
| NM04 | 1D and 2D FFT | fixed arrays and transform count |
| NM05 | Streaming array operations | effective memory throughput |
| PS01 | Independent parameter sweep | repeat a fixed set of physical jobs, worker scaling |
| PS02 | Persistent-worker parameter sweep | pre-warmed QD01/QD02 processes, validated independent jobs |
| EN01 | Endurance | repeat validated cold jobs, monitor sustained rate and failures |
| EN02 | Persistent-worker endurance | fixed QD01/QD02 jobs, sustained rate and sampled resource observations |

The current Standard core comprises exactly the 16 implemented non-chemistry CPU cases above. Optional chemistry, optimal control and the larger rovibrational ladder are not blockers for core scoring; chemistry remains separately reviewed.

## Profiles
- smoke: tiny deterministic cases for tests; never a hardware score.
- quick: fixed small workloads for basic comparison.
- standard: fixed realistic CPU workloads for routine comparison.
- extended: fixed large cases with explicit memory requirements.
- endurance: time-budgeted repetitions of a fixed workload, with checkpointed results; compare rate over equal durations or intervals.

Exact sizes are calibrated on real machines, then frozen with each case revision. No machine-dependent resizing in scored cases. A run can have a time limit; timeout is a censored result, not an invented score. Profile names alone do not imply cross-version comparability.

## CLI examples
    uv sync --locked
    uv run laserbench list
    uv run laserbench run --profile quick
    uv run laserbench run --profile standard --category quantum-dynamics
    uv run laserbench sweep --benchmark QD01 --workers 1,2,4,8,auto
    uv run laserbench endurance --hours 8
    uv run laserbench compare results/a.json results/b.json
    uv run laserbench report results/comparison.json --format html

Use the optional chemistry extra; GPU backends remain planned. Provide documented PowerShell and POSIX shell setup without global dependency installation. No benchmark writes data outside its output/temp directories by default.

## Architecture
Python package `laserbench` under src/. Registry of independently testable case definitions. Each case provides immutable metadata, deterministic preparation, timed compute, validation, resource estimates, and metrics. Runner launches isolated workers with thread limits set before importing numerical libraries. Reporting reads saved JSON only; no rerun required. Results schema and case revisions versioned independently.

## Acceptance
- CI smoke tests on macOS, Windows and Linux, and explicit real-machine checks where architecture-specific capabilities matter.
- Numerical validation must pass before a performance number is eligible.
- Raw times, precision, thread settings, completed work, provenance, failure/skip status and peak memory when available in JSON.
- Comparisons reject incompatible workloads and show missing cases, not aggregate misleading subsets.
- First machine comparison includes single-worker, multithreaded applicable kernels, sweep throughput, and sustained rate; report observed memory constraints.
- Public release only after review of scientific accuracy, licensing and data privacy.
