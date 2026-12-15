# Stage 81: opt-in BLAS/LAPACK environment comparison

Reuse the Stage 78 matrix cases (complex128 NumPy GEMM and full Hermitian
eigensystem), fixed dimensions, numerical validation, memory guards,
screening and three fresh-process confirmations. No FFT, changed solver,
participant score, network activity, or dependency installation during
measurement. The objective is same-machine software environment comparison,
not a CPU-only score.

## Candidate environments

The existing locked uv environment can be used for the installed default
OpenBLAS or Accelerate build. For a controlled comparison on Windows x64
or Linux x64, create *separate* conda-forge environments. See
[conda-forge BLAS switching](https://conda-forge.org/docs/maintainer/knowledge_base/#blas)
and [SciPy linear algebra debugging](https://docs.scipy.org/doc/scipy/dev/contributor/debugging_linalg_issues.html).
Example candidate setup commands (not a solved platform lock):

    conda create -n laserbench-openblas --override-channels -c conda-forge python=3.12.11 numpy=2.2.6 scipy=1.15.2 psutil=7.0.0 threadpoolctl=3.7.0 pip "libblas=*=*openblas"
    conda create -n laserbench-mkl --override-channels -c conda-forge python=3.12.11 numpy=2.2.6 scipy=1.15.2 psutil=7.0.0 threadpoolctl=3.7.0 pip "libblas=*=*mkl"

Choose a common Python patch version if unavailable, and keep all application
package versions fixed. Do not alter the participant environment. Activate
each separate environment and run the same clean source checkout through
`PYTHONPATH` (PowerShell: `$env:PYTHONPATH = (Resolve-Path src).Path`;
POSIX: `export PYTHONPATH="$PWD/src"`). Do not install the v4 package:
its SciPy pin is different. The conda-candidate-v2 profile pins SciPy 1.15.2
because the Windows solve could not find 1.15.3. The candidate also pins threadpoolctl 3.7.0, whose upstream changelog documents the Windows conda OpenBLAS detection fix (#240). The participant lock remains on 3.6.0. Both conda environments
must use the same versions; do not directly compare with the uv-default profile.
Do not run uv sync in these conda environments. Record `conda list --explicit`
privately to reproduce a solved environment. The program retains a sanitized
conda package inventory when present (including package hashes if provided
by conda). It never exports package URLs, local paths or channel credentials.
The source uv.lock digest is not proof that conda builds match the uv lock.

The two example solves and actual oneMKL execution are not yet validated on
lab hardware. A failed solve is a configuration issue, not a zero performance
score. oneMKL availability depends on platform and architecture; do not assume
an Apple Silicon build. The existing default Accelerate build is supported
only as explicitly build-declared evidence, not verified native thread control.
oneMKL has Intel Simplified Software License terms; see
[Intel license FAQ](https://www.intel.com/content/www/us/en/developer/articles/tool/onemkl-license-faq.html).
No third-party binaries are redistributed here; license and packaging approval
would be separate. The external conda installer is not included or invoked by
this tool.

## Measure

Activate the intended environment and run from the exact reviewed clean
source checkout, with a fresh output directory outside it:

    python scripts/characterize_blas.py measure --runtime-profile conda-candidate-v2 --commit REVIEWED_FULL_COMMIT --family openblas --output-dir ../blas-openblas --budget 900
    python scripts/characterize_blas.py measure --runtime-profile conda-candidate-v2 --commit REVIEWED_FULL_COMMIT --family mkl --output-dir ../blas-mkl --budget 900

Run the second command only in the separate MKL environment. For the locked
uv default build use `uv run --locked python scripts/characterize_blas.py ...`
with `--runtime-profile uv-default`.
Add --tiers 1 for a short run. --family accelerate requires NumPy build
declarations for both BLAS and LAPACK. The family is a testable expectation,
never inferred from CPU vendor, OS or environment name.

Each numerical result is eligible only if the observed native evidence
supports the requested family. MKL/OpenBLAS require at least one reported
BLAS pool and no contrary BLAS pool or explicit contradictory build family.
Generic conda link declarations are allowed when the loaded pool is observed.
Accelerate needs explicit NumPy build declarations and no contrary pool.
Unknown/mixed backends are not assigned a timing by name. Original numerical
evidence is kept on a rejected trial with its original worker status.
This is not proof of dispatch of every operation or the actual active
thread count. Native map cap retest remains limited to the documented
uniform OpenBLAS clamp; other control mismatches stay incomplete.
A changed backend identity suppresses recommendations.

## Compare

Use matching source commit, size plan, Python patch, application package
versions, CPU scope and machine metadata; run on the same physical machine
under matched power/load conditions. The latter are operator responsibilities.
Matching metadata is not physical-machine authentication.

    python scripts/characterize_blas.py compare --left ../blas-openblas --right ../blas-mkl --output ../blas-comparison.json

JSON retains raw-derived confirmed latency ratios for matching requested
counts, and a separately labeled best-confirmed ratio which may compare
different thread requests. Values greater than one favor the right
environment. Missing confirmations remain missing. Raw confirmation
records are re-read and checked for case, backend and numerical validity.
No extrapolation, cross-size aggregate, or ranking entry. This diagnostic
uses the existing local map and is not a hostile-input archive validator.

The best-confirmed comparison may be influenced by search and budget,
compiler, NumPy/SciPy build, native libraries and scheduling. To attribute
effects to BLAS more specifically, repeat within the same conda build with
only the reviewed BLAS variant changed, inspect recorded package inventory
and runtime evidence, and repeat in alternating order. No claim that MKL
uses AVX-512 or is faster without measured evidence.
