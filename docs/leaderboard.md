# Laboratory leaderboard (planned)

Status: offline preview implemented on a feature branch; authenticated server and official release remain planned. The preview can be developed independently of the optional endurance run.

## Purpose
Provide an enjoyable opt-in internal leaderboard on a lab-managed server. Members can run the same benchmark release on their own machines and voluntarily submit results. The leaderboard is not a measure of individual research ability.

## Offline preview

The first implementation consumes only the canonical local Standard `benchmark.zip` files created by the runner. It does not extract ZIPs to disk or upload data. Use an explicit machine alias, not an individual's name. Pin the reference archive by SHA-256 (PowerShell: `Get-FileHash -Algorithm SHA256`; macOS: `shasum -a 256`). Keep those original bytes locally; changing the reference changes the ranking series.

    uv run --locked laserbench leaderboard --reference results/reference/benchmark.zip --reference-sha256 FULL_LOWERCASE_SHA256 --reference-alias M4-Pro --entry Windows-i9 results/windows/benchmark.zip --output results/leaderboard.html

Replace FULL_LOWERCASE_SHA256 with the actual 64-character lowercase digest. Repeat --entry ALIAS ZIP to add machines. Use --format json with a new output path for structured data. Existing outputs are never overwritten. The board includes the reference and accepted candidates; rejected entries are listed and produce exit status 2. Input paths and raw user-supplied guidance are not exported. Diagnostic archives with additional NL02 or endurance JSONs are not canonical Standard bundles: use the original standard/benchmark.zip instead.

The provisional core index is the geometric mean over exactly 16 valid Standard core cases, normalized to a fixed reference of 1000. Categories have their own geometric means; chemistry, native-thread probes and endurance are excluded. The separate Auto index uses uncapped, uninterrupted QD02 Quick PS02 with 32 validated jobs and a valid one-worker baseline. It reflects whole-machine throughput, not equal-worker performance. An unavailable Auto value never becomes a zero and does not remove a valid core ranking. Equal numerical scores share a rank; statistical ties are not inferred.

The intake checks bounded compressed/uncompressed sizes, allowed filenames, duplicate entries, SHA-256 digests, current case identities, fixed serial measurement policy, timing/check consistency, environment metadata, pinned core dependency versions, and matching reference commit and lock digest. It does not verify that a self-reported machine actually ran the code, that the lock was used, or that unrelated workloads were absent. Core records with unobserved native pools remain labeled. Optional files are parsed and hash-checked but their metrics are not used in rankings. Do not submit measurements from CI or uncontrolled loads as official references. By default the preview requires exactly matching recorded benchmark commits. A local administrator-reviewed compatibility series can explicitly allow multiple commits, as described below.

No remote server, persistent participant account, public submission, cryptographic authentication, history or official score is implemented in this stage. The ZIP reader has local-input safeguards but is not a complete security boundary for untrusted network requests.

## Compatibility series

For an unchanged measurement protocol across reporting-only changes, keep the same reference bundle and dependency lock. An administrator reviews the full source diff, including benchmark execution, imports, dependency resolution, numerical algorithms, validation, timing and environment collection, before approving an additional commit. Do not approve changed workload contracts merely because a case ID is unchanged. The current registry and recorded-data checks remain mandatory. An incompatible change requires a new series and reviewed reference. Review is manual; neither the policy nor a submitted hash establishes code authenticity.

An administrator-owned local JSON policy has the following fields:

    {"schema_version":1,"kind":"leaderboard-series","series_id":"standard-preview-v1",
     "reference_bundle_sha256":"<64 lowercase hexadecimal characters>",
     "lock_sha256":"<64 lowercase hexadecimal characters>",
     "approved_commits":["<40 lowercase hexadecimal characters>"]}

Keep the exact reference ZIP bytes, policy bytes and policy digest together. Do not accept a policy supplied by the submitting user. Compute its SHA-256 locally and add `--series results/series.json --series-sha256 FULL_LOWERCASE_SHA256` to the leaderboard command. Without these options, exact-commit matching is unchanged. The report records the series ID, policy hash, full approved commit set and each entry's actual commit. Updating the approved list changes the policy hash but does not rescale the existing reference. No official reference or series is automatically installed. The registry still represents only the current workload contract, not a historical multi-revision execution environment.

## Proposed architecture
- Keep the benchmark runner offline-capable and independent of the server.
- Add an explicit submit command taking a local result file, a participant-selected display alias, and a configured server URL. Show what will be sent before submission; never auto-upload.
- A small self-hosted web application (proposed FastAPI + SQLite, server-rendered pages) validates result schema, case compatibility and eligibility, stores submissions and displays rankings. Deployment should use a lab-approved host, authenticated lab access, HTTPS or trusted private-network transport, backups and restricted write permissions.
- No hard-coded lab hostnames, usernames, IP addresses, device serials, absolute paths, raw environment dumps or unpublished parameters. Retain only whitelisted benchmark metadata and display aliases. Server logs and retention need explicit policy; allow participants to remove submissions.
- Treat uploads as untrusted data: strict JSON schema, size limits, finite numeric bounds, request authentication and rate limits. Never execute uploaded code or interpret uploads as commands. No arbitrary HTML from users.
- A local benchmark result is self-reported and cannot prove hardware identity or honest timing. Show self-reported status; optional supervised runs can be separately labeled. Do not imply cryptographic verification of performance.

## Rankings
- Separate leaderboards for single-job latency, parameter-sweep throughput, and category scores (quantum dynamics, nonlinear optics, OPO, laser dynamics, chemistry, numerical kernels).
- Only compare identical case revisions, profile, backend/algorithm, numerical precision and thread policy. Separate optimized and reference modes. Include benchmark release, machine configuration, date, workers/threads and validation status.
- No overall rank from incomplete case sets. Show missing/failed cases and distinguish ties or measurement noise. Keep historical scores by version; do not silently rescale a frozen reference.
- Display best valid submission per participant/machine and compatible ranking class by default, with optional history and per-case comparison. Provide filters and charts; optional user-selected machine aliases.
- Only publish scores after numerical validation. Smoke tests and CI timing are never eligible.

## Acceptance criteria
1. Two independent computers running the same released benchmark can explicitly submit results and see a correctly sorted ranking.
2. Invalid, incompatible and malformed results are rejected or clearly separated; no rankings based on missing cases.
3. Local execution works without network access; server failure cannot lose the local result.
4. Authentication, privacy, deletion, backups and deployment documentation are tested in the lab environment.
5. No public access or lab deployment without maintainer and lab approval.

## Deferred decisions
Hosting OS, access method, authentication, reference machine, category weights and lab data-retention rules will be decided after the scoring and results schema are stable.

The [local result collection](local_collection.md) is an offline precursor only. Its byte-preserving archive is not a sanitized submission format or an authenticated leaderboard.
