# Roadmap

Status labels: planned / in progress / implemented / verified. A stage is verified only when its stated checks have actually run. Use focused branches and review gates; no automatic main merges.

| Stage | Scope | Completion criteria | Status |
| --- | --- | --- | --- |
| 0 | Specification and contribution protocol | Maintainer reviews design, benchmarking rules, validation and migration policy | verified |
| 1 | Package, CLI, registry, isolated runner, JSON schema, environment metadata | install and smoke test on three OS families; schema and CLI tests | implemented (three-OS smoke CI passed; formal schema and lock added in stage 10) |
| 2 | Numerical kernels | validated dense/sparse/FFT cases; deterministic workload revisions | implemented (three-OS smoke CI passed; calibration pending) |
| 3 | Quantum dynamics | TDSE, Lindblad, sparse Radau; independent reference tests | implemented (three-OS smoke CI passed; calibration pending) |
| 4 | Optical propagation | NLSE soliton and later GNLSE; analytic and convergence checks | implemented (three-OS smoke CI passed; calibration pending) |
| 5 | Parametric optics | three-wave mixing, pulsed OPA, OPO cavity map; balance and threshold tests | implemented (three-OS smoke CI passed; calibration pending) |
| 6 | Laser dynamics | rate equations, mode-locking cavity map; steady-state and convergence checks | implemented (three-OS smoke CI passed; calibration pending) |
| 7 | Quantum chemistry | optional PySCF RHF/DFT/MP2; fixed geometries and energy references | implemented (all six CI jobs passed; fixed external energies and calibration pending) |
| 8 | Parallel sweeps and endurance | worker scaling, memory guard, resumable results, sustained throughput | implemented (all six CI jobs passed; long-duration calibration pending) |
| 9 | Comparison and reporting | compatible case matching, relative metrics, missing-case handling | implemented (all six CI jobs passed; provisional indices only) |
| 10 | First real hardware comparison and v0.1.0 | Mac/Windows measurements, documented limitations, reproducible release | in progress (locked CI passed; preview Quick/Standard real-machine comparison completed; warm-sweep recalibration and release gates pending) |

Stages 1–4 plus a minimal sweep runner can provide an early desktop comparison before all optics and chemistry workloads are ready. Calibrate standard sizes on M4 Pro, then freeze; verify both platforms using the same case revision. Keep the first release CPU-focused. Later releases add GRAPE, advanced GNLSE, CCSD(T), optimized C++/Numba/GPU backends, curated machine results and optionally GitHub Pages.

## Stage 10 follow-up

PS02 persistent-worker QD01/QD02 sweeps: all ten CI jobs passed; DOP853 Standard and Radau Quick and Standard follow-ups measured. Preserve PS01 and EN01. See [warm sweeps](docs/warm_sweeps.md). Chemistry phase profiling: all ten CI jobs passed; follow-up measured; observed storage-path change motivates memory/lifecycle diagnostic (all ten CI jobs passed; real-machine measurements completed on both platforms). Standard chemistry r3 fixes the budget at 2048 MB and records storage-path observations; all eleven CI jobs passed; ordinary r3 calibration completed on Mac and Windows; independent energy references pending. Native BLAS build/runtime metadata is collected by the diagnostic; effective runtime thread verification remains pending. EN02 persistent-worker endurance: all ten CI jobs passed; 15-minute runs completed on both platforms; Windows launcher-monitor defect motivated resource monitor v2; CI and Windows recheck pending. Eight-hour operation remains optional. Extended core profile: 16 CPU cases implemented, all ten CI jobs passed; initial full-size measurements on both platforms: 15 of 16 cases passed; Extended NL02 r1 failed on both platforms. Local exploratory refinement supports a 16384-point r2 candidate; locked real-machine validation pending. Extended chemistry, extended sweeps and release scoring remain deferred; the larger chemistry workload still requires its own budget and validation study. Versioned result schema, catalog and recorded-data review: all eleven CI jobs passed; release approval pending. Offline SVG report panels and local result collection: all eleven CI jobs passed each.

## Current priority — lab participant MVP (2026-12-11)

This supersedes earlier proposed default suite scope and development priorities.
Follow [the MVP acceptance contract](docs/lab_participant_mvp.md). First recover
and validate pending audit branches; then calibrate a short, fixed participant
contract; integrate a concise local result and measured guidance; build and
test platform ZIPs; perform fresh-reference and actual lab-network acceptance.
Defer optional advisor features and longer diagnostics. No public release,
ranking migration or live deployment before the acceptance gates.

## Historical user-facing benchmark plan

Prioritize a short one-command Standard suite (target 5–10 minutes on typical lab machines; actual calibration pending). Use the unchanged 16 Standard serial workloads and short QD02 Quick PS02 sweep with one, physical-core count when distinct, and auto. Optional chemistry is separate. Quick and Extended are selectable. Endurance is opt-in, with 15-minute checks and optional eight-hour dedicated-node operation; never a required routine benchmark or leaderboard gate. Full scientific validation and frozen-reference review remain release gates. Suite wrapper and operating guidance implemented: short native-thread probes for NM01/NM02/NM04, measured QD02 Quick worker recommendation, and clearly labeled general guidance for every measured case. all eleven CI jobs passed; measured end-to-end runtimes pending.

## Lab leaderboard development

Stage 11 (in progress; offline preview merged after all eleven CI jobs passed; reviewed compatibility series merged after all eleven CI jobs passed; local persistent ranking store and loopback browser dashboard merged after all eleven CI jobs passed; opt-in local browser import merged after all eleven CI jobs passed; managed participant ownership merged after all eleven CI jobs passed; authenticated loopback API and explicit client merged after all eleven CI jobs passed; HTTPS-only WSGI adapter merged after all eleven CI jobs passed; authenticated browser views merged after all eleven CI jobs passed; administrator backup and recovery merged after all eleven CI jobs passed; real bundle integration pending; official scoring still gated): optional self-hosted internal leaderboard with explicit result submission, version-compatible rankings, per-category and throughput views, and privacy/access controls. See [leaderboard proposal](docs/leaderboard.md). Deployment is not required for the first hardware comparison.

## Stage 12 — first-run experience

Cross-platform first-run helper, clean-checkout preflight and offline report entry page merged after all eleven CI jobs passed. Disposable existing-result ranking rehearsal merged after all eleven CI jobs passed; private real-bundle execution pending. Linux Gunicorn TLS staging candidate merged after all twelve CI jobs passed, including real TLS with synthetic records; no lab deployment. TLS lifecycle extension merged (#38). Supplemental Standard numerical reference checks passed for all 16 core cases (#37, #39–42); unified evidence capture/aggregation merged and verified (#43). Conservative Git compatibility screening (#44), local archive preflight (#45), Linux staging readiness (#47), retained backup generations and systemd templates (#48), and real TLS transport bounds (#49) merged after their CI checks passed. Actual systemd activation and browser staging (#46) remain unverified. Target-machine calibration, continuum/refinement limitations and formal release gates remain open. No benchmark contract changes. Production server selection, independent numerical review and release preparation remain separate gates.

## Stage 13 — release and adoption review

Use the [release and adoption checklist](docs/release_checklist.md). Separate local preview distribution, frozen official scoring and lab-network deployment; no gate is automatically approved by passing CI. Prioritize actual evidence and usability over adding further infrastructure.

## Organization adoption
The personal public development repository is the current canonical source. Prefer transfer to the laboratory organization once ownership, access, licensing and maintenance are agreed. If the lab instead wants an independent downstream variant, document fork/upstream ownership and release synchronization. Avoid unsynchronized copies. Recheck connector permissions, CI policy, secrets, Pages, remote URLs and branch protections after transfer. Do not transfer, publish or change permissions without the owner explicitly requesting it.
