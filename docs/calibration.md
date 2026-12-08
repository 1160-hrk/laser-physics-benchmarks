# Stage 10 — real-machine calibration

Status: pre-release calibration, not an official score or release. Use exactly the same verified Git commit and committed uv.lock on both computers. Install Git and uv first, authenticate to the private repository, and use native Apple Silicon macOS / native x86-64 Windows. WSL is a separate comparison class. Do not paste credentials or private paths into reports.

## Setup

POSIX shell and PowerShell (same commands, except shell activation is not required):

    git clone https://github.com/1160-hrk/laser-physics-benchmarks.git
    cd laser-physics-benchmarks
    git checkout --detach <agreed calibration commit>
    uv python install 3.12
    uv sync --locked --extra chemistry
    uv run --locked --extra chemistry laserbench info

If PySCF cannot be installed on an actual machine, use `uv sync --locked` and omit `--extra chemistry` from EVERY uv run command. Missing chemistry is explicit; overall-with-chemistry will be unavailable. Do not use emulation as a hidden substitute. Python minor version is fixed; record exact patch level. Keep the checkout clean. Results under results/ are ignored by Git.

## First measurement

Connect AC power, avoid battery saving, sleep, concurrent heavy jobs and large downloads; do not change machine settings without understanding the implications. Record the conditions actually used; the helper does not modify power mode or disable sleep. On the Mac use:

    uv run --locked --extra chemistry python scripts/calibrate.py --phase quick --output-dir results/mac-quick --ac yes --power-mode normal

On native Windows PowerShell use:

    uv run --locked --extra chemistry python scripts/calibrate.py --phase quick --output-dir results/windows-quick --ac yes --power-mode normal

Replace the self-reported power-mode flag if the actual setting differs. The helper first runs a full unscored smoke suite, then Quick single-thread (three timed repetitions, warm-up), numerical kernels with four requested native threads (if at least four logical CPUs), and the independent TDSE sweep (1,2,4,8,auto). Every worker has a 1800 s timeout; this is a per-worker limit, not an estimate of total runtime. Do not leave a laptop running if heat or fan behavior suggests a problem. No fixed completion time is guaranteed. A failed smoke suite stops the remaining steps. Other failures are retained; a memory-capped sweep is diagnostic only. Output directory must not exist.

The helper generates manifest.json, smoke.json, single.json, native4.json, sweep.json and a local calibration.zip containing only available summary JSON files. Raw sweep jobs remain in the adjacent SQLite journal; keep it locally, and share only if needed after reviewing metadata. No automatic upload. Send the two calibration.zip bundles to the maintainer for review, even if tests fail. A partial run can be useful. Do not delete raw results or publish preview numbers.

## Second measurement

Only after inspecting Quick results (accuracy, coverage, environment, timing and memory), use the same commands with `--phase standard` and fresh output directories. Standard sizes may require substantial time. Choose workload revisions before freezing the reference. If a size changes, bump its revision and remeasure both PCs. The Standard helper runs the same four steps; it does not launch a multi-hour endurance run automatically.

Endurance, when the short measurements are acceptable:

    uv run --locked --extra chemistry laserbench endurance --benchmark QD01 --profile standard --workers auto --hours 8 --timeout 1800 --output results/endurance.json

Resume with the exact same options plus --resume and the original file. Active batch wall budget can be exceeded by the last batch; do not infer temperature or energy without actual measurements.

## Review and release gates

- Same commit, lock digest, native architecture and declared settings; record differences rather than hide them.
- Inspect all statuses and validation checks, including Quick and Standard; check solver step counts, runtime distribution, RAM and completion.
- Calibrate workload sizes/tolerances on scientific and resource grounds; never loosen gates solely to improve scores. Validate independent references and relevant grid refinement at final sizes.
- Compare single.json against single.json, native4.json against native4.json, and sweep.json against sweep.json; keep separate comparison metrics.
- Compare measured whole-machine capacity and fixed-worker throughput, noting capped/failed configurations. A 10% ratio is a review trigger, not an automatic disposal rule. Record actual wall power if energy economics matter.
- Formal schemas, locked installation on target platforms, a frozen baseline and explicit coverage policy precede official scores. External chemistry energy references and full-sized convergence evidence remain required. No public release, organization transfer or leaderboard deployment without approval.
