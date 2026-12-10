# Fresh adaptive ranking store and API candidate

Use a new database. No legacy result import, reuse, migration or deletion.
Initialization requires an explicitly digest-pinned new reference archive,
approved measurement commit and lock, with all 25 metrics valid. The
administrator can export a board locally using adaptive-rank board.
No fabricated calibration data are provided.

The independent SQLite application ID and schema reject existing legacy
databases. Reference configuration is fixed; preview checks the approved
series and recomputes the projection from uploaded JSON. Confirmation
accepts only a server-issued short-lived single-use ticket and explicit
consent. The transactional insertion repeats eligibility checks, prevents
duplicate archive reuse under another alias, and rejects reference alias
reuse. At least one comparable metric is required; invalid or missing
metrics are not zeros. For each machine alias, the latest accepted run
is displayed, with all metrics taken from that run, never cherry-picked
across history. No global aggregate score is defined.

The transport-independent /v2/board, /v2/preview and /v2/confirm dispatch
functions are not yet wired into a network listener. The caller must
serialize pending state, enforce TLS, exact Host, request framing,
body/response limits, rate limits and lab-level access policy.
The API has no participant account or individual IP registration
requirement; network exposure remains a separate deployment decision.
Machine aliases and submitted timings are unauthenticated. Only a
whitelisted derived projection is stored; original archive stays with
the participant for audit. No remote deletion or administrative endpoint.
No production database or service changes in this stage.
