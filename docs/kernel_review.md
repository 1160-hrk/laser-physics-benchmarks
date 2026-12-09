# Supplemental numerical kernel reference review

Run `uv run --locked python scripts/review_kernels.py` with one native thread from the locked environment. The separate Linux CI job uses the five full Standard workloads and retains the original production validation gate (1e-10).

| Case | Additional checks |
| --- | --- |
| NM01 | 1536-square complex GEMM: 81 stratified direct dot products including boundaries, with separate real/imaginary compensated summation via math.fsum; scaled by the sum of absolute products. Production random projection check still required. |
| NM02 | All 1024 eigenpair residuals and full orthogonality matrix; compare all eigenvalues with SciPy LAPACK evr instead of NumPy's evd driver. |
| NM03 | Full million-element vector against direct linear five-tap convolution, including boundaries and complex off-diagonal signs. |
| NM04 | Full 262144-point and 512-square transforms compared to NumPy FFT; selected direct 1D/2D DFT bins including DC, Nyquist and negative frequencies; full inverse error. Direct phases use integer modulo before conversion. |
| NM05 | All eight million elements checked in bounded chunks against wider-than-binary64 arithmetic rounded once. Verify logical traffic = 40 bytes per element per iteration (two reads and one write in the add, one read and one write in the multiply). |

All additional errors must be finite and no greater than 1e-10, with absolute error for the stream and normalized errors for field/matrix comparisons. Sampled dot products do not establish every GEMM entry independently. LAPACK and FFT implementations can share vendor libraries or PocketFFT code; the direct DFT and complete eigenpair residuals are complementary checks, not proof of independent library implementations. The stream reference requires a wider longdouble format on the Linux review runner; its small test is skipped on platforms with binary64 longdouble. The production benchmark remains unchanged and portable. Logical traffic is an algorithmic byte count, not measured DRAM traffic or a hardware bandwidth claim. No timings, official scores or release approval follow from this review.
