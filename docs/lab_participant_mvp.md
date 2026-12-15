# Lab participant MVP

Maintainer direction, 2026-12-11. This is a release objective, not a
claim that the existing builds meet the acceptance criteria.

## Participant workflow

1. Download the ZIP for Windows x64 or the appropriate macOS architecture.
2. Extract the entire archive and double-click Start LaserBench
   (.cmd or .command, or a supported equivalent). No manually typed
   shell commands, administrator rights, preinstalled Python, Git or
   compiler should be required. Respect OS trust and signing policies.
3. Enter a machine alias, review a brief setup/measurement notice, and
   start. Detect the CPU, memory and operating environment automatically.
4. Obtain a local browser-readable report with validated compute
   capability, requested parallel settings and actionable recommendations.
5. Explicitly approve the sanitized submission to the lab service.
   Show the current lab leaderboard and the machine's relative position;
   offer a separate double-click ranking viewer without remeasurement.

Initial environment provisioning is allowed if automated and clearly
reported. Measure it separately from the benchmark, and test on a clean
machine with no Python, uv or Git in PATH. Avoid unnecessary dependencies
and downloads. Investigate bundled locked runtime/wheels if first-run
network or installation latency is unacceptable. No security bypass.
Local results remain usable if the ranking server is unavailable;
submission retry must not require repeating computation.

## Measurement budget and scientific contract

Target approximately 600 seconds from START after setup to the local
result on representative ordinary lab PCs. Include process startup,
warmup, adaptive screening, confirmation, validation and local report
generation in that wall-time target. Record network setup and upload
separately. Calibrate on physical machines, including a slower desktop
and the Apple Silicon laptop; a faster many-core system should also
be evaluated before asserting broad scalability. Record actual durations,
not an estimate based solely on compute times or CI.

Use a small fixed set of representative scientific workloads and fixed
problem sizes, numerical accuracy and timed scopes. Candidate coverage:
sparse TDSE/Radau, density-matrix evolution, nonlinear/laser dynamics,
dense linear algebra, FFT, independent-job process throughput and
memory bandwidth. Choose representative workloads through calibration,
not by retaining every current metric or adding new cases. Retain
meaningful size distinctions where affordable. Expensive Extended
full eigensystems and broad arbitrary-size scans are optional.
Do not silently resize scored inputs according to hardware. Preserve
fixed work, validate every measured output, confirm selected parallel
settings independently and distinguish single-job latency from
independent-job throughput. Search must include usable CPU extremes
where safe, respect RAM/CPU scope, and expose incomplete search and
unobserved thread limits. No global maximum claim.

A slow machine may exceed the target or return a clearly labeled partial
result under a measured deadline policy; do not treat timeout as zero
performance, substitute different workload sizes or rank partial
category coverage against full coverage. A fast machine must not be
penalized merely for completing many jobs; retain sufficient evidence
within a reviewed transport budget. Actual acceptance thresholds and
the exact fixed metric set will be frozen only after calibration.
Use a new versioned reference series and new measurements on all machines.
Do not use historical performance results for this series.

## Result and guidance

A concise first screen should show machine and environment, category
performance, rank/reference ratios when available, measured fastest
parallel settings and the practical resource-saving alternative,
with a clearly labeled missing/partial result. Report relevant workload
size, requested threads or processes, numerical validation state,
memory constraints and the basis of each recommendation. Keep general
algorithmic advice separate from measured settings. No unsupported
optimal settings for arbitrary research code. Raw data and detailed
confirmation samples can be linked rather than crowding the initial view.

The ordinary user does not select advanced tuning parameters, run a
command, choose a server address, install a compiler, or configure
per-machine IP allowlists. Use the reviewed lab network and trusted
server configuration; no private configuration, certificates with
private keys, raw personal data or live database in the public repo.
Preserve the existing explicit consent and HTTPS/identity checks.

## Release gates and order of work

- Recover pending review branches and obtain passing correctness,
  cross-platform and submission integration tests. No merge before
  maintainer review. CI is not a performance calibration.
- Establish a calibrated short participant measurement contract and
  record end-to-end runtime, repeatability, coverage, resource limits
  and numerical eligibility. Confirm that shortening the suite does
  not make results dominated by startup or measurement noise.
- Produce the local summary, operating guidance and lab ranking view
  from the same validated evidence, with graceful offline behavior.
- Build version-pinned platform ZIPs; verify extraction, double-click,
  clean-machine setup, local report, consent and result registration.
  Test paths with spaces, OS trust prompts, interruptions, and retry.
- Initialize the fresh reference only after measured contract review;
  test the actual lab service and distribution on physical machines.

Advanced mixed/custom tuning, algorithm selection, arbitrary user code,
long-duration endurance, GPU, detailed cache/NUMA diagnostics and large
batch prediction remain optional research/developer features. Do not
add them to the default workflow or delay MVP solely for them. Existing
advanced functionality need not be removed.

## Known starting limitations

The existing distribution builder already generates platform launchers
and a separate ranking viewer, but automated provisioning, signing/trust
and actual clean-machine usability are not established for the current
adaptive series. The 25-metric full adaptive plan is not a calibrated
ten-minute default. A shorter contract needs implementation and new
hardware tests, and current measurement audit branches need review/CI.
This document does not authorize live deployment or certify a release.

## Optional combined distribution (Stage 92)

The [private release kit](lab_release_kit.md) assembles two separately reviewed
platform ZIPs without changing the Participant v4 measurement or ranking
contract. Ordinary users may continue to use the original standard package.
Advanced diagnostics remain optional and local-only. All acceptance gates
above remain explicit; assembly and CI do not authorize deployment.
