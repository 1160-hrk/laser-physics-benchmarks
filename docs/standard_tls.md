# Standard TLS for participant access (candidate)

The preferred deployment uses an institution-authorized stable DNS name,
a normally trusted TLS server certificate with that exact DNS SAN, and
restricted laboratory ingress. Certificate issuance is not permission to
expose the application. The ranking remains an unauthenticated self-reported
service and the same network authorization and IP restrictions apply.

## Server

Keep the existing loopback Gunicorn bind and the original
LASERBENCH_RANKING_HOST=127.0.0.1:8443 transport setting. In explicit open-lab
mode, configure LASERBENCH_RANKING_DNS_HOST with the exact authorized DNS
authority, for example bench.example.invalid or bench.example.invalid:18443.
Remove LASERBENCH_RANKING_PILOT_HOST before selecting DNS mode. These options
are mutually exclusive. Standard HTTPS omits :443 in the authority. Configure
the private service-owned certificate chain (leaf followed by intermediates)
and matching private key at the existing TLS configuration paths. Readiness
checks file ownership/permissions, key consistency, validity and exact DNS
SAN, not public chain trust. Verify that separately from the actual clients.

The canonical DNS Host replaces the old IP-based HTTP authority. The listener
remains 127.0.0.1:8443; no proxy, firewall, DNS record or public listener is
created by this configuration. A DNS-only certificate is not expected to
cover 127.0.0.1. Use the DNS URL even for local health probes, explicitly
routing the local connection to the loopback socket, for example:

    curl --noproxy '*' --connect-to bench.example.invalid:443:127.0.0.1:8443 https://bench.example.invalid/v1/board

Never bypass TLS validation. The old Windows loopback probe is not a DNS
mode health check. Preserve the old configuration and certificate for
rollback, close ingress before reconfiguration, and verify DNS resolution,
actual TLS trust in managed Python and browsers, network restrictions, restart
and renewed-certificate operation. No changes to DB or scoring are required.
A renewal service and safe deployment/restart hook remain separate work.

## Client and package

For DNS mode the local administrator configuration replaces certificate
and certificate_sha256 with the single field tls_trust set to default-ca.
The server field is the exact HTTPS DNS origin. The other existing
configuration fields and source CIDRs remain mandatory. The launcher uses
Python's default trusted CA configuration and hostname verification (DNS SAN,
no common-name fallback), not a user-installed leaf or disabled checks.
The package builder includes no lab-cert.pem in this mode. Certificates
renewed under a trusted CA with the same DNS identity do not by themselves
require a participant package update. Verify actual trust on each supported
Python/platform; a CA trusted by a browser is not necessarily trusted by
every Python distribution. Do not silently fall back to an insecure or
pinned-certificate mode.

The legacy explicit pinned IP certificate configuration and current
loopback/IP-pilot deployment continue to work. They are rehearsal modes.
Distribution to normal users is gated on browser and launcher success
without manual certificate installation on a clean client.

## Institutional prerequisites

Obtain authorization for the DNS record, server address, intended client
ranges, TLS issuance and restricted inbound service. Institution-supported
ACME (prefer an authorized DNS validation method when appropriate) can
reduce renewal effort without opening a public HTTP listener. Do not assume
authorization or a DNS record exists, solicit credentials through Git, or
publish real IPs, certificate keys, EAB secrets, configuration or ranking
archives. Test the standard CA path using synthetic DNS-only certificates
in CI; these are not evidence of actual institutional issuance or trust.
