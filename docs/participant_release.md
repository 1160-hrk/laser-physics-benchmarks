# Participant release delivery (lab preview)

## Participant experience

1. Join the authorized laboratory network.
2. From the laboratory's restricted GitHub Releases page, download the ZIP
   matching the machine's operating system and architecture.
3. Extract the entire ZIP (Windows: right-click, Extract All; macOS: Finder).
   Open the extracted LaserBench directory, not the compressed archive.
4. Double-click Start LaserBench.cmd or Start LaserBench.command.
   Enter a non-personal machine alias and type START to consent to local measurement.
   Review the local report and type REGISTER only if you separately consent to
   submission. Keep the machine plugged in and awake; first-time downloads
   are extra to the approximately ten-minute measurement target.
5. The existing client automatically opens the verified ranking snapshot after
   registration. View Rankings.cmd or View Rankings.command refreshes the
   ranking independently, without repeating the benchmark. Register Saved Results
   retries an existing saved result without repeating the benchmark.

No manual Python, uv, or Git installation is required with a validated package.
No administrator privileges or OS trust-store modification are required by
the launcher. Do not bypass endpoint security or OS warnings.

## Distribution boundary

Keep the public source repository and the laboratory participant release
repository separate. Use an institution-approved **private** GitHub
repository with read access for intended participants, or an approved internal
download page if GitHub accounts are unsuitable. The public repository may
host source-only releases and generic documentation, never the configured lab
ZIPs, real IP/CIDR settings, private keys, raw results, or database backups.
The lab profile is bundled in the private ZIP to avoid imposing a separate
configuration step on participants. Do not upload the private ZIP to public CI
artifacts. Do not automatically approve a public repository based on its name.

The administrator builds Windows x64 using [Windows pilot](windows_pilot.md)
and macOS arm64 using [private lab distribution](lab_distribution.md).
Use the exact reviewed launcher commit and existing approved measurement
commit/lock. Review upstream tool pins, licensing, and architecture.
Retain ZIP SHA-256 digests and verify each package before publishing.

Create a draft prerelease in the verified private repository with clearly
named ZIP assets (LaserBench-windows-x64.zip, LaserBench-macos-arm64.zip,
LaserBench-macos-x64.zip only when individually accepted). Review repository
visibility and access, asset checksums, and the release notes before publishing.
Never publish placeholder assets or claim official scientific scoring approval.

## Acceptance gates and next stages

- Record exact launcher commit, package digest, OS/architecture, whether
  dependency tools were already installed, and actual end-to-end results.
- Verify clean setup and authorized network admission, a disallowed client,
  registration, independent ranking viewing, cancellation, and error recovery.
- Verify a repeated alias uses the intended same-machine history semantics.
- Maintain the same numerical workload and existing score/provenance rules.
- A live browser URL is a separate deployment change: the current private
  self-signed certificate is trusted by the pinned client, not ordinary
  browsers. Use approved DNS and browser-trusted TLS, preserve network
  admission and validate read-only access before enabling a live dashboard.
  Keep the local verified snapshot as fallback. Do not disable TLS checks.
- A signed standalone app is optional after the script packages are accepted.
  CI should build/test generic or synthetic packages only; production lab
  configuration must remain in approved private storage.

This document defines a candidate release path, not a published release.

## Current v4 integration candidate

The [integration review](lab_preview_v4_integration.md) records the source pins,
acceptance boundaries and remaining approval steps. The optional [combined
kit](lab_release_kit.md) preserves the original participant package and adds
separate unranked diagnostics. No score migration or live service change is
required for the combined kit. Do not publish the configured ZIP publicly.
