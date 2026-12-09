# First run

This is a development preview, not a released hardware ranking. Install Git and uv using their official installation instructions. Do not run an arbitrary downloaded shell script or disable PowerShell security policies to install this project. The benchmark itself does not need administrator privileges.

## Obtain the reviewed checkout

Use the repository URL and exact reviewed commit provided by your lab administrator. In a terminal or Windows PowerShell, clone into a new directory and check out that commit. Do not discard changes in an existing research checkout. No first-run command updates Git or changes the selected commit. All participants in a comparison should use the same approved benchmark identity and dependency lock.

## One command

From the repository directory, run:

    uv run --locked --python 3.12 python scripts/first_run.py

uv prepares the locked project environment and may download Python and packages on the first run. This needs network access and a writable user environment. Subsequent runs can work offline when the environment and necessary cached dependencies are already available. The helper checks the Python minor version, clean Git checkout, installed editable source location, recorded package commit, raw working-lock bytes against the committed lock, and exact installed core package versions (including the optional chemistry pins when requested). This is a local consistency check, not a package signature or hardware provenance verifier. It runs the existing Standard suite and creates a timestamped results directory. It does not alter workloads, thread policies, validation, power settings or scoring.

Use the following optional modes:

    uv run --locked --python 3.12 python scripts/first_run.py --setup-only
    uv run --locked --python 3.12 python scripts/first_run.py --profile quick
    uv run --locked --python 3.12 python scripts/first_run.py --open
    uv run --locked --python 3.12 --extra chemistry python scripts/first_run.py --chemistry

The setup-only mode checks the environment without measuring. Chemistry is optional and requires its locked extra. Use --profile extended for the larger core suite; it does not support chemistry. Keep the machine awake and minimize other workloads. The helper never disables sleep or changes OS settings. Use --ac yes --power-mode normal only if those are the actual conditions; otherwise leave unknown or specify the actual options. Installation time is additional to measurement time. The measurement time depends on the machine and is not guaranteed.

## Results

Open index.html in the printed results directory for links to available core, parallel, native-thread, chemistry and operating-guidance reports, the manifest and benchmark.zip. --open explicitly opens this local file in the default browser when available. Partial/interrupted results are labeled; original measurements and exit status are preserved even if an index cannot be generated. No upload occurs, even when a browser opens. Before sharing a ZIP, review its metadata; only use the approved explicit submission workflow.

If setup reports a dirty checkout, use a new clean checkout of the reviewed commit; do not run a destructive Git cleanup command. If optional chemistry cannot install, use the core-only command without the chemistry extra. If locked installation fails, retain the error and consult the administrator instead of regenerating the lock or using an arbitrary package version. See [benchmark modes](benchmark_suite.md), [ranking](leaderboard.md), and [calibration](calibration.md).

For a shorter participant-facing sequence, see the [local preview quick start](local_preview.md). The reviewed commit must still be supplied by the administrator.
