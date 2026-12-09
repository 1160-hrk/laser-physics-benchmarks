# Linux TLS staging runtime

This is a loopback-only rehearsal of the WSGI application with a maintained HTTP server, not a configuration for exposing the ranking service to a laboratory network. Gunicorn 27.0.1 is selected for the initial Linux candidate (MIT license; PyPI release 2026-11-12). See the [package release](https://pypi.org/project/gunicorn/27.0.1/) and [settings reference](https://gunicorn.org/reference/settings/). Recheck advisories before deployment. macOS and Windows remain benchmark client platforms; the server runtime is targeted at Linux.

## Separate environment

From the reviewed checkout on Linux, use an unused private environment directory outside the measurement checkout:

    export UV_PROJECT_ENVIRONMENT=/absolute/private/path/server-venv
    uv sync --locked --python 3.12
    uv pip install --require-hashes --only-binary :all: --python "$UV_PROJECT_ENVIRONMENT/bin/python" -r deployment/requirements-staging.txt
    uv pip check --python "$UV_PROJECT_ENVIRONMENT/bin/python"
    "$UV_PROJECT_ENVIRONMENT/bin/python" scripts/staging_tls_check.py

The server addition is pinned independently of uv.lock to the published universal wheel SHA-256. Gunicorn 27.0.1 without extras has no mandatory runtime dependencies. Installation requires hashes and binary wheels, and checks the resulting environment. The existing benchmark dependencies still use uv.lock. This does not pin the OS, OpenSSL or build toolchain. No server dependency is installed by the normal benchmark setup. Do not measure performance from the server environment. The script uses OpenSSL, temporary synthetic measurement bundles, a disposable managed DB, ephemeral credentials, a one-day self-signed certificate with IPv4 loopback SAN and an ephemeral unprivileged port. It trusts the certificate only in the test context; it does not add a CA to the machine trust store or disable verification. The actual CLI Client uses SSL_CERT_FILE only within the disposable test. CI runs the same script in a separate Linux job. A port allocation race can make the test fail; retry only after inspecting the failure.

## Manual staging

For a dedicated administrator-owned disposable managed DB, set absolute LASERBENCH_RANKING_DB, LASERBENCH_STAGING_CERT and LASERBENCH_STAGING_KEY paths, LASERBENCH_STAGING_PORT (default 8443) and LASERBENCH_RANKING_HOST=127.0.0.1:8443 (matching the port). Restrict the directory and private key permissions, use a non-root account, and run:

    "$UV_PROJECT_ENVIRONMENT/bin/gunicorn" --config deployment/gunicorn_staging.py 'laserbench.rank_wsgi:from_environment()'

Do not set GUNICORN_CMD_ARGS, override configuration options, forward the port, use a reverse proxy, or open firewall access. Do not use a live ranking DB for rehearsal. Stop the foreground service before removing temporary files.

The candidate uses a single synchronous worker, TLS 1.2 or later, exact loopback binding, disabled forwarded scheme trust and control socket, request-line/header limits, bounded backlog and worker timeout. These settings and application limits are not proof of complete transport hardening. Do not send real participant credentials or measurements to the test. The test verifies actual TLS certificate validation, rejection of an untrusted certificate and wrong Host, authenticated API registration/history, cross-owner deletion denial, browser-cookie login and revocation. The lifecycle checks also exercise cross-owner confirmation, consumed-ticket replay, logout token and Origin enforcement, session replacement, and a full server restart: committed history and revocation persist while pending previews and sessions do not. It is not an actual browser automation test, complete malformed HTTP/framing audit, public certificate test, or laboratory deployment. Raw HTTP limits and threat review, production TLS, service identity, upstream connection limits, firewall, backups, and lab authorization remain deployment gates. See [deployment contract](ranking_deployment.md).

The supplemental transport-bounds candidate exercises plaintext rejection, oversized request target/header, unsupported GET body, invalid upload media type, excessive declared upload size and invalid confirmation. It verifies subsequent valid requests, global admission rejection with Retry-After, unchanged committed data and service recovery after restart. It uses bounded requests to disposable loopback only; it does not establish rejection of every ambiguous HTTP framing, connection exhaustion or recovery after the rate window without restart.
