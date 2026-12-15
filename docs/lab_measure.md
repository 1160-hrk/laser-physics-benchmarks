# Guided lab measurement (candidate)

After the administrator prepares a reviewed launcher checkout, a trusted local
configuration and a public TLS certificate, participants with Git and uv
installed run one command from the launcher directory:

    uv run --locked --python 3.12 python scripts/lab_measure.py --config lab-config.json

Connect to the named laboratory network first. Enter a machine alias (not a
person's name), read the ten-minute planning estimate and power/load advice,
and type START. The estimate excludes first-time setup and is not a maximum;
older PCs may take longer. START explicitly authorizes the measurement,
transfer of its complete locally generated ZIP, and registration on success.
This new guided opt-in path intentionally uses one combined advance consent;
the existing rank-client interactive SEND and REGISTER steps are unchanged.
No user must manage a credential. No unattended scheduled upload is enabled.

The launcher checks the configured certificate-file digest and verifies TLS
server identity using that certificate, with no proxy or redirect. On every
API connection it checks the actual socket's local IPv4 source against
administrator-approved CIDRs before any HTTP request. This and successful
server access are connectivity checks, not proof of institutional affiliation,
SSID membership, or participant identity. The administrator must establish
the correct lab network ranges, ingress allowlist, approved IP allocation,
and trust boundary. Do not infer that the whole campus subnet is a lab network.
If disconnected or using an unapproved source, stop; do not bypass verification.

The launcher checks the server's reference, series, approved measurement commit
and lock before setup, before measurement and before transfer. It provisions a
separate dedicated clean checkout at the exact administrator-pinned commit;
it never executes a commit selected solely by the server or modifies an
existing research checkout. It runs that commit's first-run preflight and
unchanged Standard core suite. It does not include optional chemistry or
endurance, or change scoring. Power/load conditions remain unknown unless
measured by an approved measurement implementation. It keeps the local result
directory and archive. On successful local validation it sends the ZIP,
compares the server projection and policy against local values and confirms
the preview. Failed validation stops registration. Network errors or
interruption can leave local results or an ambiguous confirmation response:
check the ranking before retrying; do not assume a failed response means no
commit. The existing manual client can submit a retained compatible archive.
After registration the launcher retrieves a fresh ranking over the same verified
TLS connection, generates a timestamped local HTML snapshot, and opens its
file URL in the browser. No browser certificate installation or DNS request
is needed for viewing the snapshot. If the display fails after a successful
registration, do not repeat the measurement: use the read-only viewer.

    uv run --locked --python 3.12 python scripts/lab_measure.py --config lab-config.json --ranking-only

This retrieves a current board without measuring or submitting. The HTML
contains a retrieval timestamp and is not live; run the viewer again to
refresh. Local snapshots remain in the workspace in separate ranking-* folders
and should be handled as internal lab data. A directly visited remote HTTPS
URL still requires browser trust; this workflow deliberately does not open it.

## Administrator configuration

Supply a local JSON file with exactly these fields (illustrative placeholders,
not usable configuration):
- server: exact authorized HTTPS IPv4 origin including port
- certificate: path relative to the configuration file, or absolute path
- certificate_sha256: full SHA-256 of the public certificate file
- network_name: human-readable laboratory network name
- source_networks: explicit authorized IPv4 CIDRs (at least /16 precision)
- repository: administrator-reviewed HTTPS Git clone URL ending in .git
- measurement_commit: full approved 40-character commit
- lock_sha256: approved lock digest
- reference_bundle_sha256: expected server reference digest
- series_sha256: expected server series digest

Keep actual network addresses and private ranking identifiers outside source
control. Distribute the public certificate and config via a trusted channel;
never distribute the server private key. Provide a reviewed launcher release
and the required Git/uv bootstrap separately. This command assumes those
prerequisites; a zero-install native desktop package is not implemented.
Do not use the launcher itself as the measurement checkout or approve a new
measurement revision merely to make the launcher work.

The launcher is a candidate until CI and real-machine tests pass. Synthetic
tests do not establish institutional network ownership or actual runtime.
