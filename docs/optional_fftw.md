# Stage 80: opt-in FFTW backend diagnostic

This is a local, unranked optimized-system comparison. It retains the six
fixed Stage 79 shapes, inputs, precision, transforms, normalization,
validation tolerance, iterations and timing repetitions. No change to the
participant-pilot-v4 protocol, source pin, package distribution, server or
base uv.lock. No installation occurs during measurement.

## Optional dependency and licensing

The pyFFTW 0.15.1 wrapper uses BSD-3-Clause terms for its own code, while
FFTW is available under GPL-2.0-or-later or a separate commercial license.
See the [wrapper license](https://github.com/pyFFTW/pyFFTW/blob/master/LICENSE.txt),
[FFTW terms](https://www.fftw.org/doc/License-and-Copyright.html) and
[PyPI files](https://pypi.org/project/pyFFTW/0.15.1/#files).
The MIT-licensed repository contains only adapter source and wheel hashes,
not FFTW binaries. No FFTW wheel or linked binaries are repackaged in the
participant ZIP. This opt-in local installation is not approval to
redistribute a combined binary; redistribution and license obligations
require separate review.

The optional requirements file pins exact CPython 3.12 wheels for Windows
x64, macOS ARM64/x64 and glibc Linux x64/aarch64 from official PyPI hashes.
Unsupported platforms fail closed (no source build, no fallback).
Only the optional wheel is installed, with no dependency resolution;
NumPy, SciPy and other packages remain fixed by the existing base lock.
A file hash identifies the selected wheel on installation; the report
records the requirements-file hash, actual extension digest and runtime
versions, not proof of every linked shared library or installed wheel hash.

## Run in a separate environment

Use a clean reviewed development checkout. On macOS/Linux:

    export UV_PROJECT_ENVIRONMENT="$HOME/.laserbench-fftw-env"
    uv sync --locked --python 3.12
    uv pip install --python "$UV_PROJECT_ENVIRONMENT/bin/python" --no-deps --require-hashes --only-binary :all: -r diagnostics/fftw-requirements.txt
    uv pip check --python "$UV_PROJECT_ENVIRONMENT/bin/python"
    uv run --locked --no-sync python scripts/diagnose_fft.py --commit REVIEWED_FULL_COMMIT --output-dir ../fft-backends --budget 900 --fftw
    unset UV_PROJECT_ENVIRONMENT

On Windows PowerShell:

    $env:UV_PROJECT_ENVIRONMENT = "$HOME\.laserbench-fftw-env"
    uv sync --locked --python 3.12
    uv pip install --python "$env:UV_PROJECT_ENVIRONMENT\Scripts\python.exe" --no-deps --require-hashes --only-binary :all: -r diagnostics/fftw-requirements.txt
    uv pip check --python "$env:UV_PROJECT_ENVIRONMENT\Scripts\python.exe"
    uv run --locked --no-sync python scripts/diagnose_fft.py --commit REVIEWED_FULL_COMMIT --output-dir ../fft-backends --budget 900 --fftw
    Remove-Item Env:UV_PROJECT_ENVIRONMENT

Choose a fresh output directory outside the checkout. Do not reuse the
participant environment. Check each command exit status before continuing.
Use --tiers 1 for a short trial. Without --fftw the Stage 79 backend
selection is unchanged. A missing or incompatible optional package must
not silently substitute SciPy or NumPy.

## Timing and interpretation

SciPy and FFTW use the same explicit worker-request grid. NumPy retains
its API-default worker policy. FFTW uses the NumPy-compatible pyFFTW
interface, FFTW_ESTIMATE, overwrite_input=False, and a process-local
interface cache enabled with a long keepalive. The untimed warmup precedes
three measured blocks; output allocation and any cache lookup, copies,
normalization or remaining plan overhead are included in the measured
high-level call. Cache hits are not verified. First warmup-block time
(including all round trips, not isolated planning time) is recorded
separately. This does not measure the theoretical maximum FFTW kernel
performance or guarantee a particular native thread count.

FFTW's requested OpenMP count matches the FFT worker request; BLAS pools
are independently requested to use one thread. CPU equivalents are
observations, not exact active-thread counts. Every setting needs two
valid launches with matching input, binary and runtime identity. FFTW
extension hash, pyFFTW version, FFTW version and planning policy are
retained. Some Windows wheels expose an empty FFTW version string;
record null (unobserved), retaining the exact wrapper pin and extension hash.
No FFTW version is inferred from the wheel name. Different shapes have different work and are not scored together.

The optional CI explicitly installs the pinned wheel on three OS families
and exercises all small shapes with one and two requested FFTW threads.
These tests establish numerical and execution compatibility, not speedup.
Real lab measurements must establish whether Windows benefits, and a
separate planned-FFT or oneMKL comparison may follow. No ranking migration.
