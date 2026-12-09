# Laboratory leaderboard (development preview)

Status: offline preview, compatibility series, persistent ranking store and local browser dashboard merged; opt-in local browser import merged; managed participant ownership merged; authenticated loopback API and explicit client merged; HTTPS-only WSGI deployment adapter merged; authenticated browser views merged; verified administrator snapshot and recovery commands merged. Linux loopback TLS staging, readiness checks and retained backup generations are implemented and tested with synthetic fixtures. Real browser staging, actual systemd activation, lab deployment and official release remain open. The preview can be developed independently of the optional endurance run.

## Purpose
Provide an enjoyable opt-in internal leaderboard on a lab-managed server. Members can run the same benchmark release on their own machines and voluntarily submit results. The leaderboard is not a measure of individual research ability.

## Offline preview

The first implementation consumes only the canonical local Standard `benchmark.zip` files created by the runner. It does not extract ZIPs to disk or upload data. Use an explicit machine alias, not an individual's name. Pin the reference archive by SHA-256 (PowerShell: `Get-FileHash -Algorithm SHA256`; macOS: `shasum -a 256`). Keep those original bytes locally; changing the reference changes the ranking series.

    uv run --locked laserbench leaderboard --reference results/reference/benchmark.zip --reference-sha256 FULL_LOWERCASE_SHA256 --reference-alias M4-Pro --entry Windows-i9 results/windows/benchmark.zip --output results/leaderboard.html

Replace FULL_LOWERCASE_SHA256 with the actual 64-character lowercase digest. Repeat --entry ALIAS ZIP to add machines. Use --format json with a new output path for structured data. Existing outputs are never overwritten. The board includes the reference and accepted candidates; rejected entries are listed and produce exit status 2. Input paths and raw user-supplied guidance are not exported. Diagnostic archives with additional NL02 or endurance JSONs are not canonical Standard bundles: use the original standard/benchmark.zip instead.

The provisional core index is the geometric mean over exactly 16 valid Standard core cases, normalized to a fixed reference of 1000. Categories have their own geometric means; chemistry, native-thread probes and endurance are excluded. The separate Auto index uses uncapped, uninterrupted QD02 Quick PS02 with 32 validated jobs and a valid one-worker baseline. It reflects whole-machine throughput, not equal-worker performance. An unavailable Auto value never becomes a zero and does not remove a valid core ranking. Equal numerical scores share a rank; statistical ties are not inferred.

The intake checks bounded compressed/uncompressed sizes, allowed filenames, duplicate entries, SHA-256 digests, current case identities, fixed serial measurement policy, timing/check consistency, environment metadata, pinned core dependency versions, and matching reference commit and lock digest. It does not verify that a self-reported machine actually ran the code, that the lock was used, or that unrelated workloads were absent. Core records with unobserved native pools remain labeled. Optional files are parsed and hash-checked but their metrics are not used in rankings. Do not submit measurements from CI or uncontrolled loads as official references. By default the preview requires exactly matching recorded benchmark commits. A local administrator-reviewed compatibility series can explicitly allow multiple commits, as described below.

No remote server, persistent participant account, public submission, cryptographic authentication or official score is implemented in the offline preview. The ZIP reader has local-input safeguards but is not a complete security boundary for untrusted network requests.

## Compatibility series

For an unchanged measurement protocol across reporting-only changes, keep the same reference bundle and dependency lock. An administrator reviews the full source diff, including benchmark execution, imports, dependency resolution, numerical algorithms, validation, timing and environment collection, before approving an additional commit. Do not approve changed workload contracts merely because a case ID is unchanged. The current registry and recorded-data checks remain mandatory. An incompatible change requires a new series and reviewed reference. Review is manual; neither the policy nor a submitted hash establishes code authenticity.

Use the [conservative Git tree compatibility screen](compatibility_audit.md) as a preliminary change/provenance check. It never replaces the explicit review or approves a commit.

Before selecting a provisional reference, optionally create a private, non-activatable review draft from the original canonical Standard ZIP:

    uv run --locked --python 3.12 python scripts/propose_series.py --reference PATH_TO_ORIGINAL_ZIP --reference-sha256 FULL_SHA256 --reference-alias MACHINE_ALIAS --target FULL_TARGET_COMMIT --output results/series-review-draft.json

The draft checks current archive intake, the pinned original bytes, full Git ancestry, matching recorded/historical/target locks and the source screen. It records the current ranking contract fingerprint, proposed commits, conditions and review warnings. A successful run is not approval, even if the source screen passes. A changed lock or invalid archive fails; manual source review can remain outstanding in a valid draft. The draft is deliberately rejected by the active series-policy reader. Review original journals, measurement conditions, scientific evidence, native-thread limitations and source changes separately. Keep draft and measurements private. Only after explicit administrator approval create a separate policy with the exact approved commits and pinned reference. Do not convert a draft automatically or use a derived diagnostic wrapper as the frozen reference.

An administrator-owned local JSON policy has the following fields:

    {"schema_version":1,"kind":"leaderboard-series","series_id":"standard-preview-v1",
     "reference_bundle_sha256":"<64 lowercase hexadecimal characters>",
     "lock_sha256":"<64 lowercase hexadecimal characters>",
     "approved_commits":["<40 lowercase hexadecimal characters>"]}

Keep the exact reference ZIP bytes, policy bytes and policy digest together. Do not accept a policy supplied by the submitting user. Compute its SHA-256 locally and add `--series results/series.json --series-sha256 FULL_LOWERCASE_SHA256` to the leaderboard command. Without these options, exact-commit matching is unchanged. The report records the series ID, policy hash, full approved commit set and each entry's actual commit. Updating the approved list changes the policy hash but does not rescale the existing reference. No official reference or series is automatically installed. The registry still represents only the current workload contract, not a historical multi-revision execution environment.

## Persistent local ranking store

The administrator can initialize a separate SQLite database for one reference and reviewed compatibility policy. This is not the raw-byte collection database, a multi-user service, or a network security boundary.

    uv run --locked laserbench rank-store init --reference results/reference/benchmark.zip --reference-sha256 FULL_LOWERCASE_SHA256 --reference-alias M4-Pro
    uv run --locked laserbench rank-store add results/windows/benchmark.zip --alias Windows-i9
    uv run --locked laserbench rank-store history --alias Windows-i9
    uv run --locked laserbench rank-store board --output results/leaderboard.html
    uv run --locked laserbench rank-store remove FULL_SUBMISSION_BUNDLE_SHA256

Use --db PATH before the operation to select a separate database; the default is results/ranking.sqlite3. Optional --series and --series-sha256 are accepted at initialization. The reference and approved commit list are immutable for this database version; updating the approved list requires a reviewed migration (not yet implemented) or a new database. A fingerprint of the core case identities, Quick QD02 identity and explicit ranking contract version prevents silent reuse after incompatible contract changes. Maintainers must increment the ranking contract version if the scoring or intake contract changes.

Only the validated projection (machine alias, whitelisted hardware and power metadata, case medians/categories, eligible Auto rate/worker count, recorded commit and lock, bundle digest and observation flags) and administrator configuration are stored. Source ZIPs, arbitrary guidance text, paths and full environment dumps are not persisted. Keep original ZIPs separately for scientific re-audit. The store has a 1000-submission limit, rejects repeated bytes under a different alias and prevents reusing an alias for different recorded machine metadata. Aliases are case-insensitive for uniqueness; the original spelling is retained. Identical bytes under the same alias are idempotent. Repacking a ZIP may change its hash; this is not anti-cheat or identity verification.

Each alias retains its accepted measurement history. The default board selects the highest core index per alias (newest registered run for an exact tie). Category and Auto values come from that same selected run, not independent maxima. The fixed reference is always present. Removing a non-reference record recomputes the selection. The administrator can remove records by full digest; no participant authorization is implemented yet. SQLite secure_delete is enabled for writes, but this is not guaranteed erasure of backups, old reports, filesystem snapshots or copies. Store files must be writable only by the trusted administrator. Internal checksums detect accidental corruption, not malicious database changes. All scores remain provisional.

The next step is an authenticated service with explicit participant ownership, safe request limits, upload preview/consent and tested deployment controls. Do not expose this CLI or database directly to the network.

## Local browser dashboard

After initializing the ranking store and explicitly importing local benchmark bundles, run:

    uv run --locked laserbench rank-web

Open http://127.0.0.1:8765/ on the same computer. Use --db PATH or --port NUMBER to select a local database or port. Stop the viewer with Ctrl+C. It provides category and overall sorting, Auto throughput sorting with missing values kept unranked, a per-machine view of all 16 case medians, hardware metadata and registered history. All displayed scores refer to the selected best-core run; raw validation and tuning guidance stay in the original benchmark reports.

This standard-library HTTP viewer is read-only by default and binds exclusively to IPv4 loopback. It rejects other Host headers and cross-site browser requests, uses escaped HTML and restrictive content headers, and suppresses request logs. POST routes are disabled unless local import is explicitly enabled. It is not a production server, and it is not an authentication boundary against other users or processes on the same computer. Do not expose it through a reverse proxy, tunnel or port forwarding. A lab-network deployment needs separate authenticated submission, ownership, transport, operational controls and security review.

## Opt-in local browser import

    uv run --locked laserbench rank-web --allow-local-import

On the same computer, open http://127.0.0.1:8765/ and select Import a benchmark ZIP. Choose the original Standard benchmark.zip and a nonpersonal machine alias. The preview validates archive contents, compatibility, existing aliases, duplicates and capacity without writing to the ranking database. It displays the exact whitelisted stored projection and provisional core/Auto indices; explicitly check the consent box and confirm to register. The server revalidates the same archive bytes and repeats eligibility checks inside the insertion transaction. No supplied filename is used as a path; no arbitrary files are extracted. The archive is held temporarily in memory, not saved by the server. Only one preview can be pending; it expires after ten minutes, is replaced by a subsequent valid preview request, and the confirmation ticket is single-use. Keep the original archive locally for re-audit.

The opt-in mode accepts only loopback, same-origin POST requests with an unpredictable form token, bounded body and recognized form fields. It is still an administrator-local prototype; a token is not a participant login or proof of authorization. Anyone able to use the local browser service can import under an available machine alias. Do not use a reverse proxy, port forwarding or tunnel, and do not expose this service to a lab network. Authenticated user ownership, production request handling and retention policies remain separate release gates. Stop the server with Ctrl+C after importing.

## Managed participant ownership (local prototype)

Use a dedicated, newly initialized ranking database. The following operations run **on the trusted administrator's computer**, not on a participant's remote machine:

    uv run --locked laserbench rank-admin --db results/managed.sqlite3 enable
    uv run --locked laserbench rank-admin --db results/managed.sqlite3 issue
    uv run --locked laserbench rank-admin --db results/managed.sqlite3 assign PARTICIPANT_ID --alias Lab-Desktop
    uv run --locked laserbench rank-admin --db results/managed.sqlite3 accounts

Initialize that database first using rank-store init with the pinned reference and optional series. Enabling managed mode upgrades its SQLite schema version from 1 to 2 and is allowed only with no candidate submissions. Existing local databases are unaffected; do not downgrade a managed database. Older code rejects the new schema version. The administrator provisions an opaque participant ID and a randomly generated 256-bit bearer credential. Issue and rotate print the plaintext credential once; deliver it securely, never paste it into issue trackers, logs or command lines. Only its SHA-256 digest is stored; participant identifiers and credential hashes are excluded from ranking reports.

The administrator assigns globally unique, case-insensitive machine aliases, excluding the pinned reference alias. A participant can hold multiple aliases. Ownership is not inferred from hardware metadata. The participant may preview, submit, inspect their own history and delete their own results. Submission and deletion authenticate and check ownership inside the SQLite write transaction; preview is read-only, and a revoked or rotated credential cannot subsequently commit a submission. Revocation disables access but leaves existing rankings intact; an administrator may explicitly remove a run by digest. Rotate changes the credential for an active participant. Reassigning aliases, restoring revoked accounts and migrating existing nonempty local stores are deliberately unsupported at this stage. Limits: 200 participant records, 500 alias assignments, 1000 submissions.

For local integration testing only, the rank-member command prompts for the credential without echoing it:

    uv run --locked laserbench rank-member --db results/managed.sqlite3 aliases
    uv run --locked laserbench rank-member --db results/managed.sqlite3 submit results/standard/benchmark.zip --alias Lab-Desktop
    uv run --locked laserbench rank-member --db results/managed.sqlite3 history --alias Lab-Desktop
    uv run --locked laserbench rank-member --db results/managed.sqlite3 remove FULL_SUBMISSION_BUNDLE_SHA256

The submit command displays the stored projection and requires typing REGISTER before inserting; remove requires typing REMOVE. The ordinary rank-store add/remove and opt-in local browser import reject managed databases. Local rank-store board/history and read-only rank-web remain administrator-local views of the shared rankings. They are not authenticated routes. The database file and administrator commands must never be accessible to untrusted participants. This is a service-layer authorization contract, not a security boundary against users with filesystem or Python execution access. No HTTP authentication, remote access, TLS, participant accounts provisioned on a live server, or production deployment is provided here.

## Authenticated API prototype and explicit client

Start the API only on the administrator's computer with an initialized managed database:

    uv run --locked laserbench rank-api --db results/managed.sqlite3

The service binds exclusively to 127.0.0.1:8766 (choose a different port with --port). It requires the issued participant bearer credential for every implemented endpoint. Administrative account creation, rotation, revocation and alias assignment remain local administrator operations; there are no administrative HTTP endpoints.

    uv run --locked laserbench rank-client --server http://127.0.0.1:8766 aliases
    uv run --locked laserbench rank-client --server http://127.0.0.1:8766 submit results/standard/benchmark.zip --alias Lab-Desktop
    uv run --locked laserbench rank-client --server http://127.0.0.1:8766 board
    uv run --locked laserbench rank-client --server http://127.0.0.1:8766 history --alias Lab-Desktop
    uv run --locked laserbench rank-client --server http://127.0.0.1:8766 remove FULL_SUBMISSION_BUNDLE_SHA256

The client prompts for the credential without echo and does not store it. It validates the ZIP locally, displays the whitelisted projection and explicitly warns that the complete original ZIP (including optional files and environment metadata) is transmitted. Review the original archive and use only a trusted server. Typing SEND permits transfer for preview; typing REGISTER after viewing the server preview permits registration. Cancellation after SEND prevents registration but cannot undo the preceding transmission. The original local archive remains unchanged. A failed or interrupted confirmation may have committed before the response was lost; inspect history before retrying. Deletion requires typing REMOVE.

The API accepts raw ZIP bodies up to 8 MiB, bounded JSON confirmation bodies, exact routes and bearer headers; it rejects browser-origin requests, alternate Host headers and chunked request bodies. Up to four pending previews may be retained in process memory for ten minutes, one per credential. Confirmation tickets are bound to the credential hash and consumed once. The store revalidates the exact bytes, reference and series policy, credential and alias ownership before the write transaction. Credential rotation or revocation prevents later confirmation with the previous token. Requests and secrets are not intentionally logged by the prototype. The client rejects plaintext HTTP except for literal IPv4 loopback, does not follow redirects and uses certificate-verifying HTTPS connections for a future compatible deployment.

This is **not a network-deployable server**. Do not expose the standard-library HTTP listener through a reverse proxy, tunnel or port forwarding. TLS termination, production request handling, rate limiting, operational security, authenticated browser views and lab deployment verification remain outstanding. The client HTTPS transport does not imply server-side HTTPS support. Local database files must remain inaccessible to untrusted participants.

## HTTPS deployment adapter

The deployment candidate uses the existing authenticated API dispatch behind a WSGI application rather than forwarding the prototype HTTP listener. See [deployment contract](ranking_deployment.md) for the factory, exact Host and trusted HTTPS scheme requirements, process restrictions, application-level admission limits and outstanding staging checks. No production listener or new benchmark dependency is installed by the adapter.

## Authenticated browser views

The HTTPS WSGI application also exposes a read-only browser interface at the configured origin root. Participants sign in using their administrator-issued credential; the application exchanges it for an opaque session cookie with Secure, HttpOnly, SameSite=Strict and host-only scope. No participant credential is embedded in the resulting HTML or stored in the session. Session tokens are hashed in memory and expire after eight hours. Only one session per credential is retained, with a maximum of 200 sessions; a new sign-in replaces the previous session. Sign-out requires a same-origin POST and a session-specific form token. Revocation or rotation is checked against the database on subsequent authenticated requests. Restarting the service clears all sessions.

Authenticated participants may browse the shared rankings and selected-run machine details. Full measurement history is visible only to the assigned participant. The browser does not support measurement registration or deletion; continue to use the authenticated rank-client for those operations. Browser cookies do not authenticate API requests. No anonymous rankings, third-party scripts, or automatic uploads are enabled. The existing local viewer remains separate.

The HTTPS adapter still requires a real WSGI server, TLS configuration, restricted host access and staging verification before any network deployment. Browser tests exercise the WSGI contract, not an actual browser or TLS connection.

## Backup and recovery

The trusted administrator can create consistent SQLite snapshots and restore them to new, unused paths with a pinned SHA-256. See [administrator backup and recovery](ranking_deployment.md#administrator-backup-and-recovery). Backups contain private account and ownership metadata and must not be distributed as ranking exports.

## Integration rehearsal

Use the [disposable ranking rehearsal](ranking_rehearsal.md) to check the full local submission, ranking, authorization and snapshot recovery workflow with two existing compatible measurement bundles, without rerunning numerical workloads.

## Proposed architecture
- Keep the benchmark runner offline-capable and independent of the server.
- Add an explicit submit command taking a local result file, a participant-selected display alias, and a configured server URL. Show what will be sent before submission; never auto-upload.
- A small self-hosted web application (WSGI adapter + SQLite, with authenticated read-only browser views) validates result schema, case compatibility and eligibility, stores submissions and displays rankings. Deployment should use a lab-approved host, authenticated lab access, HTTPS or trusted private-network transport, backups and restricted write permissions.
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
