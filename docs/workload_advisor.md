# Stage 85: offline Workload Advisor

Combine explicitly selected local diagnostic directories into one unranked
JSON/HTML report. This is an analysis tool, not a benchmark runner or
deployment. Existing v4 participant files, reference, registry, rankings,
server and lock remain unchanged.

Use a reviewed checkout and collect all new diagnostic maps from that same
exact commit and source lock. Preserve each directory including raw trial
JSON and hybrid JSONL. Use a short nonpersonal machine alias consistently
for one physical machine. Different aliases do not authenticate hardware.

Example (replace the paths with actual diagnostic result directories):

    uv run --locked --python 3.12 python scripts/workload_advisor.py --source m4pro ../m4-native --source xeon ../xeon-native --source xeon ../xeon-fft --source xeon ../xeon-memory --source xeon ../xeon-quantum --source xeon ../xeon-hybrid --output-dir ../advisor

Repeat --source for each local result directory, including optional
BLAS maps and FFTW-enabled FFT maps. Select one run per alias, workload
and comparison contract; repeated runs of one alias are displayed without
choosing a winning machine for that group. The output directory must be
new and outside the checkout. No ZIP extraction, installation, network
request or upload occurs. Inputs are trusted local outputs, not a public
archive format or authenticated evidence.

## Evidence and comparison rules

- Require clean recorded commit, source lock digest, matching application
  package provenance, stable environment metadata and final status.
  When a diagnostic recorded after-run CPU scope, check it too.
- Reconstruct exact custom case or size identity. Re-read raw screen and
  confirmation trials, reapply numerical and control gates, reconstruct
  medians and check the recommendation where applicable. For FFT require
  two matching launches per setting, identical inputs, fixed shape and
  consistent runtime identity. For hybrid reconstruct batch rates from
  raw JSONL. No fabricated or CI-derived hardware scores.
- Use complete eligible points only. Incomplete points and rejected
  evidence appear in coverage, with no extrapolation. An invalid source
  header rejects that source invocation; correct the selected input.
- Cross-system groups require exact diagnostic family, workload, timing
  metric, Python and numerical package versions, runtime profile, commit
  and source lock. FFT includes the actual input hash and API. BLAS includes
  the identified backend family. Fixed-thread quantum cases include that
  thread request. Different OS/builds and search grids remain confounders.
  Show fastest confirmed and practical settings, not a CPU-only speed claim.
- TDSE method comparison is restricted to the same model, size, method set
  and requested native thread count; setup+compute and peak worker RSS
  are retained separately. RSS includes validation and depends on OS method.
- Local FFT backend choice compares only within one complete shape report.
  BLAS backend comparison requires matching alias, machine metadata, CPU
  scope, exact case, source and application versions. These are environment
  comparisons, not isolated causal estimates of library replacement.
- Preserve separate objectives: seconds per single job, FFT round-trip
  seconds, logical memory bytes/s, validated warm jobs/s. Do not aggregate
  them into a score. The practical setting is the source policy for a
  confirmed point; for FFT it is the smallest explicit request within
  95% of the best observed rate of that backend (NumPy API default only).

The report does not recommend unmeasured dimensions, infer actual active
threads, guarantee feasibility of a user's real problem from synthetic
memory estimates, or automatically modify research code. Different source
commits or Python patch versions are intentionally not combined, even if
their case metadata matches. This conservative policy may reduce coverage.
Use a common reviewed measurement commit for the lab acceptance run.

## Remaining acceptance

Unit integration uses synthetic timing fixtures from each diagnostic and
tests raw evidence rejection and comparison separation. CI is not hardware
performance evidence. Run the integrated maps on actual lab PCs, inspect
coverage and runtime, repeat important settings and test user-facing
packaging separately. A convenient launcher and diagnostic distribution
are not delivered by this report generator. Existing participant MVP
remains the default short benchmark.
