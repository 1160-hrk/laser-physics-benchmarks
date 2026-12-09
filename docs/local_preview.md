# Laboratory local preview: participant quick start

Use a specific maintainer-approved commit, not a moving branch. This is a development preview and does not issue official scores. You do not need a ranking server, administrator privileges or chemistry libraries for an ordinary Standard run.

## 1. Prepare

Install Git and uv from their official distribution channels. In a terminal or Windows PowerShell, use the repository URL and full reviewed commit supplied by the administrator:

    git clone https://github.com/1160-hrk/laser-physics-benchmarks.git
    cd laser-physics-benchmarks
    git checkout --detach REVIEWED_FULL_COMMIT

Replace REVIEWED_FULL_COMMIT with the actual reviewed SHA. If a checkout already exists, use a separate directory; do not reset or delete existing research files. Check the environment first if desired:

    uv run --locked --python 3.12 python scripts/first_run.py --setup-only

## 2. Measure

Connect AC power if applicable, select your normal operating mode, keep the machine awake and close unnecessary heavy workloads. Then run:

    uv run --locked --python 3.12 python scripts/first_run.py --open

Standard is the default; the intended measurement duration is 5–10 minutes on typical lab machines, not a guaranteed time. First installation is additional. Use --ac yes --power-mode normal only if these are the actual conditions. Do not compare a power-saving run and a normal-power run without noting the difference. If the command fails, retain the partial result and error; do not silently change the lock or score failed cases.

## 3. Read results

The printed local index links to the individual workload timings, native-thread probes, parallel throughput and operating guidance. A report opening failure does not invalidate completed measurements; open index.html manually. The core latency comparison is based on one requested native thread per workload. The guidance uses measured settings when available and general advice otherwise. Auto throughput is a short QD02 Quick sweep with 32 jobs, not a complete characterization of every parallel workload or of a machine with more than 32 usable logical CPUs.

## 4. Optionally share

Keep the timestamped results directory, especially benchmark.zip, manifest.json, original raw JSON and local journals. Review the contents before voluntarily providing the archive to the administrator by an approved private route. Do not post it in a public issue, PR or repository. Use an agreed machine alias rather than a person's name. No automatic upload occurs; no browser login, network service or eight-hour run is needed for ordinary participation.

Administrators: start with [local bundle preflight](ranking_preflight.md) and the [disposable ranking rehearsal](ranking_rehearsal.md), keeping the provisional reference private. Review the [release checklist](release_checklist.md) before selecting a distribution commit or enabling official scores. Existing measurements need not be repeated if their actual contract and provenance can be reviewed.

For more detail see [first run](first_run.md) and [benchmark modes](benchmark_suite.md).
