# Laboratory leaderboard (planned)

Status: design proposal, not implemented. Schedule after the core benchmark suite and real-machine comparison have been validated.

## Purpose
Provide an enjoyable opt-in internal leaderboard on a lab-managed server. Members can run the same benchmark release on their own machines and voluntarily submit results. The leaderboard is not a measure of individual research ability.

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
