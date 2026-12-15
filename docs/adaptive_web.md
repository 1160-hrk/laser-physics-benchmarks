# Fresh adaptive ranking HTTPS and browser candidate

The separate WSGI factory is laserbench.adaptive_wsgi:from_environment.
It requires an absolute LASERBENCH_ADAPTIVE_DB and exact
LASERBENCH_ADAPTIVE_HOST authority. Instantiate once in a single process
under a trusted HTTPS WSGI server; the factory does not start a listener.
The legacy application and database are unchanged.

GET / ranks machines by any of six metric groups or 25 individual metrics.
GET /machine?alias=... displays all measured values, selected parallelism,
coverage, and unavailable reasons. GET /compare?a=...&b=... compares
indices from the same fresh series. Missing metrics are never zero.
Rows with no comparable group score are displayed unranked.
Ties use competition ranks. No scripts, cookies, remote mutation or
browser upload; all user-facing values are escaped and requests use
server-side forms and links.

The CLI v2 preview/confirm/board endpoints require HTTPS and exact Host,
reject browser-origin API calls, bound body/response sizes, use a
single-process serialization lock and service-wide request limit.
The transport must additionally enforce timeouts, TLS certificate trust,
connection and request framing limits and a lab-authorized network
boundary. A request's IP address is not enrolled per machine; do not
assume the campus network as a whole is authorized. No new network
listener or live firewall configuration is created here. Browser
certificate trust is a separate operational gate.

Synthetic WSGI tests cover registration and replay, read-only pages,
partial results, cross-origin API rejection, incorrect transport and
body bounds, and service rate limiting. Actual HTTPS server staging,
launcher integration, reference calibration, and operational approval
remain pending. Scores are provisional and participant identity and
timing are not authenticated.
