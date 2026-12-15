# Managed HTTPS deployment contract (candidate)

The authenticated WSGI adapter is an application component, not a network listener or an approved production deployment. The local rank-api and rank-web listeners remain loopback-only test tools. Do not forward either to the network.

## Application entry point

Use `laserbench.rank_wsgi:from_environment()` as an application factory in a maintained WSGI server. Configure the following in the trusted service environment, not in the repository or participant requests:

- LASERBENCH_RANKING_DB: absolute path to an initialized managed ranking database (schema v2).
- LASERBENCH_RANKING_HOST: exact HTTPS Host, DNS name or IPv4 address, with explicit port if needed.

The application is mounted at the origin root and requires a single process with one application instance. A multi-threaded WSGI server is permitted, but the adapter admits one request at a time and returns 503 with Retry-After for concurrent requests. It admits at most 120 requests per rolling 60 seconds across the whole application, including failed authentication attempts. This conservative global limit is a workload bound, not protection against distributed denial of service; a malicious client can consume the shared quota. Up to four previews reside in memory. Expiry is checked on subsequent requests and confirmation; expired bytes may remain in an idle process until another request or shutdown. Restarting the process invalidates pending tickets and browser sessions, not committed measurements. Multiple processes or application instances must not be used until shared ticket, session and rate-limit state are implemented.

## Required infrastructure before lab access

1. Select and pin a maintained WSGI server and TLS endpoint in a separate deployment environment. Do not alter the benchmark measurement lock merely to add server software.
2. Terminate HTTPS with a valid trusted certificate for the configured host. Set the WSGI scheme from trusted transport configuration only; never allow arbitrary request forwarding headers to decide whether a request was encrypted. The application ignores X-Forwarded-Proto. Reject plain HTTP rather than forwarding credentials. Keep the backend inaccessible from participant networks.
3. At the HTTP layer reject ambiguous or duplicate framing and authorization headers, request smuggling, malformed targets, and oversized headers. Enforce an 8 MiB body limit before buffering, bounded connection counts, read/idle deadlines, and upstream rate limits. The WSGI adapter checks the normalized environment and body length, not raw HTTP framing. WSGI input reads depend on the server's deadlines. Never trust unreviewed proxy configuration.
4. Run under a dedicated non-privileged service identity with restricted database-directory access. Keep backups and the pinned baseline outside version control; test consistent SQLite backups and restore, and restrict backup access. Never share the database file with participants. Preserve original measurement ZIPs locally with their owners.
5. Redact credentials, session cookies, form tokens and preview tickets from logs; do not log request bodies, authorization headers or full environment. Disable unnecessary access logging or apply a lab-approved retention policy. The adapter itself does not log request bodies or credentials.
6. Verify HTTPS certificate checking, wrong-host and plaintext rejection, two-client authorization isolation, consent/expiry/replay, limits, restarts, backup restoration and loss-of-response recovery on a staging host before enabling lab access. No production network exposure or public ranking without approval.

## Client interface

The existing rank-client uses the same API routes and verifies HTTPS certificates. It must not disable certificate validation or follow redirects. The original archive is sent only after explicit SEND consent and registered only after REGISTER consent. On an interrupted confirmation, inspect owned history before retrying. No automatic submission is introduced.

## Browser interface

The configured HTTPS origin also serves authenticated read-only rankings. Participants sign in with the issued credential and receive a host-only Secure, HttpOnly, SameSite=Strict session cookie. Session tokens are hashed in memory; credential hashes are checked against the database on authenticated requests. Sessions expire after eight hours, are replaced on a new sign-in using the same credential, and are invalidated by service restart, sign-out or credential rotation/revocation. Browser POST requests require the exact configured HTTPS Origin; sign-out also requires a session-specific form token. Full histories are owner-only; selected-run summaries are shared. No browser measurement writes or cookie-authenticated API requests are allowed.

Configure the canonical host without an explicit default HTTPS port (443), as browsers omit that port from the serialized Origin. Non-default ports must appear in both Host and Origin. Verify cookie attributes, login/logout, private-history isolation, same-origin checks, rotation/revocation and restart behavior in real browsers during staging. Avoid logging Cookie, Set-Cookie and form data.

## Administrator backup and recovery

Use an existing private backup directory on a filesystem supporting hard links. For example, on the trusted server:

    uv run --locked laserbench rank-backup create results/managed.sqlite3 private-backups/ranking-snapshot.sqlite3
    uv run --locked laserbench rank-backup restore private-backups/ranking-snapshot.sqlite3 private-backups/recovery-test.sqlite3 --sha256 FULL_TRUSTED_SNAPSHOT_SHA256

The create command uses SQLite's online backup API, including committed WAL data, rather than copying a live database file. It verifies SQLite integrity, foreign keys, current ranking contract, stored checksums and recorded score eligibility, participant record format and ownership coverage. It returns the SHA-256 and non-secret counts. Restore copies the trusted snapshot to a new path, verifies the pinned hash and repeats checks before publishing. Both operations create a private temporary file in the destination directory, flush the verified file, and publish with an exclusive hard link; neither overwrites an existing destination. Unsupported filesystems fail without an overwrite fallback. The 64 MiB size limit and backup progress deadline bound the intended workload; they are not guarantees against filesystem failure or power loss. The directory must have administrator-only access; on Windows configure ACLs explicitly. These commands are not intended to inspect arbitrary SQLite uploads.

Store the digest in a separate trusted record and retain protected, preferably encrypted, off-host backups according to laboratory policy. Backups contain credential hashes, ownership, revoked account state and historical measurements. Do not commit them or send them to participants. A matching digest is not proof of authenticity if an attacker can also replace the trusted digest.

Always rehearse restoration into a separate database and compare the resulting rankings and ownership. For actual recovery, stop the service, preserve the old database and sidecars, restore to a fresh path, review the restored state, and explicitly reconfigure the service to use that path. A snapshot can resurrect previously deleted measurements or previously valid credentials: reconcile deletions, rotate credentials or revoke accounts as necessary before allowing access. Restart invalidates process-local sessions and preview tickets. No automatic replacement, backup scheduling, encryption, off-host transfer or retention policy is provided.

## Linux TLS staging candidate

See [Linux TLS staging](staging_tls.md) for the separately installed Gunicorn candidate, loopback-only TLS configuration and actual HTTPS smoke test. The initial loopback TLS staging CI passed on main at 353d8969f65ae772dce73cb30a782ad46e32f41c. Production deployment controls remain separate gates.

## Status and remaining work

The WSGI adapter shares the same API dispatch and transactional authorization logic as the loopback prototype, rather than duplicating the ranking rules. Unit/integration tests exercise WSGI environment handling, authentication, ownership, consent, request limits and admission using synthetic fixtures. They do not test raw network framing, a real TLS certificate, a deployed WSGI server, or live laboratory access. The Linux Gunicorn candidate is pinned by version and published wheel SHA-256, separately from uv.lock. The initial loopback TLS smoke test passed; extended lifecycle checks are proposed. Production ingress configuration and real browser testing remain outstanding. The source code is public; databases, participant credentials and measured archives remain private.

The supplemental [TLS transport bounds](staging_tls.md) checks are a limited loopback rehearsal, not a complete ingress security audit.

For Windows-hosted Ubuntu staging, see [WSL2 staging plan](wsl_staging.md). It does not authorize network exposure.
