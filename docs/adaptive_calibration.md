# Fresh-series real-machine calibration (pre-release)

The reference has not been selected. Do not import old results or use synthetic
CI fixtures as a reference. Calibrate the same reviewed full commit and lock on
native macOS/Windows/Linux first. The operator should use a clean dedicated
checkout, AC power, normal or appropriate performance mode, no competing heavy
work, and keep the machine awake. Record actual conditions. No global power
or affinity changes are made by the script.

    git checkout --detach REVIEWED_FULL_COMMIT
    uv sync --locked --python 3.12
    uv run --locked --python 3.12 python scripts/calibrate_adaptive.py --commit REVIEWED_FULL_COMMIT --output-dir ../adaptive-machine-01 --repeats 2 --ac yes --power-mode normal

Replace the commit and choose a new output path outside the checkout. A first
diagnostic run may use --repeats 1. Each suite has the same fixed 25-metric plan,
not a reduced smoke workload. No estimate of total runtime is guaranteed.
The helper retains each raw report, archive, independently derived projection,
and calibration.json with coverage, durations, search limits, selected
parallelism and max/min ratio across valid repeated measurements. Missing
metrics remain missing. Ratios are descriptive, not automatic eligibility
thresholds. Complete archives are reference candidates, not automatically
selected or published. A repeated run with inconsistent conditions should
be investigated. No server contact or automatic upload takes place.

Review all valid/invalid metrics, real numerical checks, memory skips,
processor-group/affinity restrictions, saturation and repeatability on
MacBook-class, conventional desktop and many-core workstation hardware.
Retain raw data locally; share only reviewed adaptive.zip and calibration.json.
A complete fresh reference can be chosen only after these checks and explicit
maintainer review. If protocol/workload changes are needed, rerun affected
machines under the reviewed final commit before initializing the ranking.

The existing platform ZIP builders now require adaptive modules when the
private config names a fresh archive reference. They identify the protocol
and remove the obsolete ten-minute estimate. The Windows first-download
wrapper and Windows/macOS portable-tool distribution preserve the same
entry point. Actual private config, vetted tool binaries, OS acceptance,
authorized network boundary and trusted delivery remain deployment gates.
Windows ARM and other architectures are not yet packaged. No old scores,
private network details or production service changes are involved.
