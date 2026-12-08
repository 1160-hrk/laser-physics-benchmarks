# Laser Physics Benchmarks

Reproducible scientific computing benchmarks for laser physics, nonlinear optics, molecular spectroscopy, and quantum chemistry.

## Status

Stage 0: design and specification. No benchmark implementation or validated hardware scores yet. Installation and CLI examples in the specification are proposed interfaces, not currently runnable commands.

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

## Initial target

Compare a 14-core M4 Pro MacBook Pro with an older Windows desktop, using validated identical workloads. The first release will focus on CPU reference implementations. Optional chemistry and optimized backends will be introduced without making them prerequisites for basic benchmarks.

Results remain local by default. Public release and organization migration require maintainer approval.
