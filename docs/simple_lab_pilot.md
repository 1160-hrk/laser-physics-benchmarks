# Low-maintenance lab pilot

Use the existing IP-pilot listener and a privately distributed, pinned
self-signed leaf certificate. No institutional DNS or public CA application
is required for this option. The client verifies the supplied certificate
and the server IP over HTTPS, checks the allowed local source network, and
renders a fresh ranking as local HTML. No browser or operating-system
trust-store modification is needed. Do not broaden network access just
because the ranking is low stakes; use only authorized participants.

The short-lived 30-day rehearsal certificate may be replaced before
distribution by a self-signed server certificate valid for 3650 days,
with the exact server IP and 127.0.0.1 as IP SANs, and serverAuth usage.
This is a deliberate low-administration tradeoff, not a public-web PKI
recommendation. Validity checking remains enabled. Keep the private key
only in the protected server state directory. Rotate immediately if
compromised, before expiry, or when the server identity changes. Existing
packages must receive the replacement certificate/config via trusted
redistribution, not by automatically trusting a certificate received over
an unverified connection. A long validity period is intended for the
application's private TLS context, not general browser trust. Validate on
target clients before distribution. No live certificate has been issued
or installed by this source change.

## One-time administrator preparation

After installing and independently verifying the chosen certificate and
restricting ingress to approved clients, run from the reviewed launcher
checkout on an authorized client:

    uv run --locked --python 3.12 python scripts/prepare_lab_config.py --server HTTPS_ORIGIN --certificate PUBLIC_CERT_PATH --certificate-sha256 VERIFIED_SHA256 --network-name LAB_NETWORK_NAME --source-network AUTHORIZED_CIDR --repository REVIEWED_HTTPS_GIT_URL --measurement-commit APPROVED_COMMIT --output PRIVATE_CONFIG_PATH

The command reads the measurement lock directly from the selected Git
commit, checks the certificate-file digest and verified TLS connection,
and captures the currently served reference and series identifiers only
if the server accepts that exact measurement commit and lock. It does not
automatically select executable code from a server response. Review the
captured configuration and keep it outside the repository. The command
does not register or change any measurement. Use the private config with
the distribution builder or the guided launcher for a first real-machine
pilot. The parent directory must already exist; the file is never overwritten.
No live network identifiers or ranking digests belong in source control.
Repeat only if the server policy, certificate, endpoint or authorized
network ranges change.

Before full distribution, verify one end-to-end real Standard submission,
ranking-only viewing, rejection from an unauthorized client, and the actual
portable tools on target Windows/macOS machines. The ten-minute guidance
is a planning estimate, not a deadline; first-time setup is extra.
