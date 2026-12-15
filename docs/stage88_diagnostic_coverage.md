# Stage 88: diagnostic coverage follow-up (candidate)

Physical Stage 87 Focused and Full tests were performed on four different
systems. All Focused points were eligible. Full excluded three hybrid
points on one high-core Windows system and one large GEMM native point
on a slower Windows system. The evidence is private; no machine aliases,
raw trial data or individual performance scores are committed.

## Changes

- Hybrid map revision 2: for GEMM, eigensystem and TDSE, screen the maximum
  single-process thread request first. Infer a ceiling only from an
  explicit, uniformly lower OpenBLAS pool count with numerically valid
  underlying work. Retain failed raw evidence; never credit its rate.
  Replace inaccessible thread-axis counts by the ceiling, deduplicate and
  execute each retained setting. Preserve process-only capacity and FFT
  workers. The Advisor re-derives the cap from the raw probe.
- Preserve TDSE warmup failure evidence without process IDs or exception
  text in the diagnostic report. Generic protocol errors remain ineligible.
- Full native stage weight increases from 20 to 35. Within a native stage,
  fixed tier weights 1, 2, 4, 8 divide the remaining budget and allow unused
  time to roll forward. This is a measured-failure-motivated heuristic, not
  proof of optimal allocation. Global Focused/Full targets remain
  900/3600 seconds, with the existing report reserve.
- Native CLI supports --dimensions to select exact fixed cases. No automatic
  resize, validation change, confirmation relaxation, participant v4
  modification, dependency change, ranking migration or server deployment.

## Candidate acceptance

Run the full existing test suite and diagnostic packaging CI. Synthetic
regression covers a 36-to-24 uniform clamp, invalid/mixed evidence,
TDSE startup evidence, independent Advisor replay, and weighted native
budget allocation. Test execution is not implied by the existence of tests.

After review of CI, use a new clean checkout pinned to the final measurement
commit. First repeat only the problematic stages on the affected machines:

    uv run --locked --managed-python --python 3.12.16 python scripts/characterize_hybrid.py --commit FULL_COMMIT --tiers 1 --budget 1800 --output-dir ../stage88-hybrid
    uv run --locked --managed-python --python 3.12.16 python scripts/characterize_native.py --commit FULL_COMMIT --tiers 3 --cases NM01 --dimensions 4096 --budget 600 --output-dir ../stage88-native

Run the new Full profile on affected machines to verify its allocation in
context before asserting complete coverage. These commands use new output
directories outside the checkout; preserve Stage 87 evidence unchanged.

Stage 87 and Stage 88 commits remain distinct comparison contracts. Do not
edit saved provenance or combine across commits by claiming they are the
same. The new reader accepts revision 1 hybrid records for historical
analysis but does not equate their source commits. A separately reviewed
compatibility policy or fresh same-commit counterpart measurements are
required for a final unified comparison. Automatic second-pass recovery,
cross-commit equivalence, variance-aware confirmation and UI refinement
are deferred until the coverage fixes are physically verified.
