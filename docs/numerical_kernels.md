# Numerical kernels: calibration preview

NM01–NM05 are candidate fixed-size workloads, revision 1, with smoke/quick/standard profiles. All remain unscored until real-machine calibration and release approval. Raw elapsed times are retained. Extended is not yet implemented.

| ID | Timed computation | Quick | Standard | Validation |
| --- | --- | --- | --- | --- |
| NM01 | Complex matrix product | 512, 4 products | 1536, 3 products | three deterministic projection residuals |
| NM02 | Full Hermitian eigensystem | 256 | 1024 | sampled residual and orthogonality, trace and Frobenius invariants |
| NM03 | Five-diagonal complex CSR SpMV | 100k, 20 products | 1M, 50 products | independent stencil |
| NM04 | 1D and 2D forward/inverse FFT | 16384 / 128², 5 rounds | 262144 / 512², 10 rounds | round trip, Parseval, direct DFT bins |
| NM05 | Two-pass float64 array triad | 1M, 10 rounds | 8M, 20 rounds | chunked elementwise check |

PCG64 inputs are seeded and versions pinned. Timed computation includes output allocation when used by the algorithm; preparation and validation are outside timing. The relative threshold is 1e-10 (absolute for the triad and normalized invariant metrics); no tolerance is adjusted by machine. Tests on CI use only smoke sizes. The repeated operations in NM01, NM03 and NM04 are independent fixed work, not time propagation.

For NM05, logical array traffic = 5 × 8 × n × iterations bytes (two array passes). Dividing by time gives an effective logical throughput, not measured DRAM traffic; caches and write allocation affect interpretation. RSS is a high-water mark including validation and allocation. Memory estimates are conservative approximations, not guaranteed limits.

The runner sets thread environment variables and uses threadpoolctl to limit discovered BLAS/OpenMP pools before compute, recording only sanitized metadata. FFT workers are separately specified to SciPy; requested counts are not proof of actual utilization. NumPy ufuncs and sparse kernels need not scale with BLAS threads.

Initial calibration commands (not leaderboard-eligible):

    python -m pip install -e .
    laserbench run --profile quick --category numerical-kernels --threads 1
    laserbench run --profile standard --category numerical-kernels --threads 1

A per-case memory guard skips when estimated arrays/workspace plus headroom exceed the available memory budget; actual library workspace may differ. Do not run additional heavy jobs concurrently during calibration.
