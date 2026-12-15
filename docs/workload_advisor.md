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
memory estimates, or automatically modify research code. By default different source commits or Python patch versions are not
combined, even if their case metadata matches. Stage 89 provides a narrow,
explicit opt-in reviewed exception described below; a common reviewed
measurement commit remains the preferred lab acceptance procedure.

## Remaining acceptance

Unit integration uses synthetic timing fixtures from each diagnostic and
tests raw evidence rejection and comparison separation. CI is not hardware
performance evidence. Run the integrated maps on actual lab PCs, inspect
coverage and runtime, repeat important settings and test user-facing
packaging separately. A convenient launcher and diagnostic distribution
are not delivered by this report generator. Existing participant MVP
remains the default short benchmark.

## Stage 89: reviewed diagnostic repair comparison

For an integrated run, use `--suite DIRECTORY` instead of repeating the
five stage paths. This checks the recorded stable suite header, stage
identity and source report hashes before replaying the raw stage evidence.
Multiple --suite and --source arguments can be combined. Select one Full
suite per machine for the cross-machine analysis; do not also include
its Focused run unless deliberately examining duplicates.

The opt-in policy `--compatibility stage87-stage88-coverage-v1` is limited
to the exact measurement commits
`0782032918d1595b6880aa49ad79ccdf6917d5e4` (Stage 87) and
`9badcf691077b0b0c1816eaa9974b80d190dc60e` (Stage 88), with the
reviewed lock, uv-default runtime, Python 3.12.16 and exactly matching
recorded numerical package versions. Only four repair workloads are in
scope: native NM01 N=4096, hybrid NM01 N=512, NM02 N=512, and the
analytic driven-chain Radau CSC TDSE N=128, spectral span 30, duration 4.
Hybrid retains warm-fixed-input-batch-wall-v2 and 1/3 second screen/
confirmation active-time targets. Exact case metadata, digest, algorithm,
precision, timing metric and objective are still grouped without change.

Review basis: the exact source comparison modifies native scheduling,
point selection and reporting, hybrid candidate-grid exploration and
error-path capture, Advisor replay, CLI, tests and documentation. The
numerical kernels, input construction, tolerances, valid-job gate,
successful warm-worker protocol, rate calculation, three independent
confirmations, recommendation rule, dependency lock and participant
registry are unchanged. Stage 88 changes the feasible requested search
grid and trial order; this is compatibility of observed system-level
metrics, not equivalence of search coverage or a controlled before/after
measurement. No other commit, dimension or changed protocol is implicitly
accepted; no transitive compatibility is inferred.

Example, with four explicitly selected local Full suites and the two
standalone repair result directories (replace with local paths/aliases):

    uv run --locked --python 3.12.16 python scripts/workload_advisor.py --suite ../mac-full --suite ../amd-full --suite ../xeon-full --suite ../i9-full --source xeon ../xeon-hybrid-repair --source i9 ../i9-native-repair --compatibility stage87-stage88-coverage-v1 --output-dir ../reviewed-advisor

Use the aliases actually recorded in the Full suites. The source reports
and raw evidence are read-only; excluded original points remain visible
in the coverage section. The policy never invents missing values or
selects one of two eligible results for the same alias and workload.
Ambiguous duplicates have no winning machine. Matching alias metadata
and CPU scope are required, not proof of machine identity. Actual commit
and source report hash remain on each source, and actual commit remains
on each member. The reviewed group records both allowed commits
separately instead of pretending a later commit produced an earlier
measurement. Strict grouping remains the default. No changes to ranking,
scoring or participant v4.

For targeted reruns use Stage 88's existing `characterize_native.py
--dimensions` and `characterize_hybrid.py --kinds` CLI arguments with
an exact reviewed measurement commit, a clean checkout and new output
directories. This stage does not automate rerun selection, merging raw
records, or cross-commit equivalence for future commits.

## Stage 90: descriptive repeatability

All complete eligible points now carry their raw-validated independent
confirmation values in `repeatability`, alongside the original settings,
fastest and preferred records. Native, memory, quantum and hybrid use
three fresh confirmation trials; FFT uses the median round-trip time of
each of its two independent launches (not individual blocks treated as
independent). The original FFT pooled median objective stays unchanged.
Quantum method-comparison rows retain each method's confirmation values.
No screening values are used as independent confirmations.

The report includes min, max and relative spread (max-min)/median of the
independent samples. The existing 95%-of-best median-rate policy stays
unchanged. Additional descriptive labels compare each setting's observed
range with all other confirmed settings:

- Within 95% across observed ranges: even its worst observed rate is at
  least 95% of every other setting's best observed rate.
- Outside 95% across observed ranges: even its best observed rate is
  below 95% of at least one other setting's worst observed rate.
- Sensitive to observed variation: neither bound holds.
- Only setting: no other confirmed setting exists.

Latency rates use reciprocal time; bandwidth and throughput use the
measured rate. The observed fastest machine's selected setting is marked
as separated only when its entire observed range is strictly better than
all other machines' selected fastest-setting ranges, and the original
comparison has a unique eligible alias per machine. This comparison
does not account for alternate setting selection or workload correlation.
All labels are descriptive, not statistical confidence intervals,
hypothesis tests, estimates of future repeatability, or guarantees that a
machine or candidate is truly best. Samples are few; conditions can drift.
The original fastest and practical settings are never replaced by the
envelope heuristic. More independent runs at important near-best settings
are appropriate when a decision is consequential.

This is analysis-only; no changes to measurement algorithms, time
budgets, validation gates, scored workload guidance, or participant v4.
Automatically allocating extra trials is a separate future change.

## Stage 91: exact workload explorer

The generated HTML opens with an offline, interactive workload explorer.
Choose a workload family, objective (single-job latency, independent-job
throughput, or logical memory bandwidth), then an exact tested size and
method/contract. The size control deliberately lists measured combinations
rather than accepting arbitrary dimensions. Different FFT APIs, fixed TDSE
models/methods, and source contracts remain separate. Selecting a combination
without evidence displays no recommendation.

For each exact contract, rows are ordered by the original practical
configuration's observed performance. The relative practical rate uses
reciprocal latency for time objectives and the measured rate otherwise.
The original fastest confirmed setting is shown separately. Equal observed
practical values are identified as ties; repeated aliases have no assigned
machine choice or relative rate. A single eligible machine is not a
cross-machine recommendation. The fastest-setting repeat separation is
descriptive and is not a confidence interval for the practical ranking.
Every row links through its comparison to the full raw-validated evidence,
including the exact comparison contract, commit and observed repeat values.

Reported installed RAM is context only, not evidence that the user's
problem fits or that the machine is currently free. FFT kernels do not
predict the performance of an entire OPO, soliton or nonlinear propagation
model; synthetic TDSE and other workloads likewise do not predict arbitrary
research codes. No automatic extrapolation, resource admission, overall
score, ranking-server access, or execution of suggested configurations.

The HTML is self-contained, works locally without a server, and uses a CSP
hash for the fixed inline filter script. It sends no data over the network.
When JavaScript is unavailable, all comparisons remain readable and the
original full evidence sections remain present. This changes the Advisor
HTML presentation only: measurements, comparison groups, numerical
validation, JSON contract, practical settings, participant v4 and rankings
are unchanged.
