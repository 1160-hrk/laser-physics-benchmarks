# Comparison and reporting

Compare existing JSON results; never rerun simulations to render a report.

    laserbench compare results/mac.json results/windows.json --output results/comparison.json
    laserbench report results/comparison.json --format html --output results/comparison.html
    laserbench report results/comparison.json --format csv --output results/comparison.csv
    laserbench report results/mac.json --format md

The first input is the reference. The reference index is 1000 by definition, not a frozen official M4 Pro score. A latency index is 1000 times reference median / candidate median; throughput uses 1000 times candidate validated jobs/s / reference validated jobs/s. A result of 100 means one tenth of reference performance for the matched metric. **All indices are provisional calibration diagnostics.** No scoring or leaderboard eligibility is enabled by this stage.

Single-job comparison requires identical case ID/revision/profile/category, canonical input digest, algorithm, precision, backend, timed scope, requested thread count, repetitions and warm-up policy. Verify stored medians against raw positive times and all validation checks. Smoke never receives a performance index. Unobserved/mismatched native pools and fewer than three repetitions are flagged; software and hardware differences are shown as environmental confounders. These ratios measure systems, not isolated CPUs. They are not proof that the recorded results are authentic.

Category indices are equal-weight geometric means only for the complete case set in the installed registry for that profile, current identities and one common thread/repetition/warm-up policy. Core and core-plus-chemistry aggregates are separate and explicitly list required IDs and coverage. Missing, invalid, incompatible cases do not receive a zero score and cannot be hidden by averaging only successful cases. Historical matched cases can show individual ratios without qualifying for a current-registry aggregate. No combination of latency and throughput indices.

Parallel comparison requires identical base case, variant scheme, revision, mode, targets, timeout, one-thread policy and timing scope. Require one uninterrupted, uncapped completed segment, all jobs validated, target reached, consistent counts/rates. Explicit equal worker options are compared; auto-to-auto may have different worker counts and is explicitly labeled a whole-machine capacity comparison. When an eligible one-worker baseline exists, report within-machine speedup Q_p/Q_1 and parallel efficiency Q_p/(p Q_1) for PS01. Resumed/capped runs remain inspectable but ineligible for comparison indices. Raw summary data is self-reported; the SQLite journal is not independently authenticated by the report reader.

JSON is authoritative; source file SHA-256 hashes identify the two inputs. HTML is standalone with escaped text, no scripts or external assets; CSV and Markdown provide tabular exports. No network or automatic upload. Report inputs are limited to 64 MiB; reject duplicate JSON keys and invalid schema version. This is a preliminary application-level reader, not a full server-side schema validator or security boundary. Reports do not establish independently verified reference energies, library equivalence, hardware identity, or official scoring.

Before release: real hardware calibration, stable reference snapshot, complete dependency lock, standard-size validation and formal schema/eligibility policy. Do not publish preview ratios as hardware scores.

PS02 warm-worker sweeps use a distinct workload ID and timing scope; valid startup warm-up records are required for eligible comparisons. PS01-to-PS02 ratios are not emitted as hardware indices.

The separate [release-review contract](release_review.md) defines a structural JSON Schema, catalog identity and recorded-data audit. It does not authorize official scores or replace manual provenance and scientific review.

For standalone SVG comparison charts and endurance trends, see [offline HTML visualization](report_visualization.md). CSV and Markdown remain tabular.
