# Fresh adaptive participant launcher candidate

The existing launcher recognizes a distinct configuration containing
reference_archive_sha256 rather than reference_bundle_sha256. It verifies
the same administrator-supplied TLS certificate, authorized network CIDRs,
reviewed checkout and locked environment before executing new measurements.
Prepare the private configuration using prepare_lab_config.py --adaptive
and a digest-pinned fresh-series reference. Do not reuse a legacy config.
The existing ZIP builders retain their entry point and source layout.

Participants select an alias and type START to authorize measurement,
transfer and registration. The launcher executes adaptive-benchmark and
adaptive-pack; a partial completed suite can proceed when local validation
finds at least one valid metric. The server must match the approved
series and independent local projection before confirmation; response
identity is checked. Local raw data and archive are retained. An
interruption or no valid metric stops registration. A failure displaying
the ranking after registration does not trigger a repeat measurement.

View Rankings retrieves a fresh verified v2 board and opens a local
read-only snapshot of the category and individual rankings. No browser
certificate installation is necessary for the snapshot; the live web
dashboard still requires browser-trusted TLS. No private network values,
certificates or measurement results are committed. No per-machine IP
registration is required by the new workflow: configure only authorized
network ranges, separately approved at deployment. Do not infer these
ranges from a pilot address. Actual TLS staging, distribution build and
clean-machine tests, new reference measurements and production migration
remain pending. Runtime has not been calibrated.
