# Restricted pilot origin

The open-lab HTTPS service remains bound to IPv4 loopback. An administrator may
configure one additional exact IPv4 authority with
`LASERBENCH_RANKING_PILOT_HOST=192.0.2.10:18443` (documentation example only).
It is accepted only with `LASERBENCH_RANKING_MODE=open-lab` and a loopback primary
authority. The TLS certificate must cover both 127.0.0.1 and the additional IP
address as IP SANs. The browser origin check follows the exact validated Host.
The API and its rate limits are shared across both authorities; no wildcard,
Host rewrite, forwarding-header trust or plaintext HTTP is introduced.

This option does not open a port or configure Windows forwarding. It is not
network authentication. Do not use a public address or a campus subnet as an
implicit trust boundary. Obtain network owner authorization, confirm the
assigned IP and authorized client addresses, and configure exact Windows
listener and ingress restrictions independently. Test approved-client access
and a denied client; verify restrictions after reboot and IP changes. Remove
the listener before removing its restrictive firewall rules. Do not publish
the service to arbitrary clients. A reviewed private overlay network or an
institutionally managed reverse proxy may be preferable for longer-term access.

Keep the old certificate and service configuration for rollback. Use a
separately generated, verified certificate/key pair; distribute only the public
certificate through a trusted channel with a pinned digest. Never disable
certificate verification or install an arbitrary global trust anchor. Browser
trust on each authorized device remains a separate operator step. A temporary
self-signed certificate needs an explicit expiry and renewal plan. For long-term
usage prefer an authorized stable DNS name and institutional TLS trust.

The synthetic TLS check connects only to a loopback socket while verifying
the alternate documentation IP in the certificate and HTTP Host. The Linux
readiness test checks both IP SANs. These tests do not establish actual
Windows forwarding or firewall enforcement. No live data, actual host
addresses or credentials are required in source control.
