# Private lab distribution (candidate)

The participant should not install Git, Python or uv manually. The administrator
builds a platform-specific ZIP with the reviewed launcher, explicit local lab
configuration, public TLS certificate, and vetted relocatable Git and uv tools.
Participants extract the entire ZIP and double-click Start LaserBench.cmd
(Windows x64) or Start LaserBench.command (macOS arm64/x64). Connect to the
named laboratory network, enter a machine name, and type START after reviewing
the approximately ten-minute estimate and measurement/registration consent.
First-time Python and dependency downloads are additional; no runtime is
guaranteed. After validated registration, the launcher opens a local HTML
ranking snapshot retrieved through its pinned HTTPS client. Double-click
View Rankings.cmd or View Rankings.command to refresh without measuring.
Neither operation requires users to download a certificate separately or
modify the browser/OS trust store. The local snapshot is not a live web page.

No administrator privileges, credential entry, global package installation,
or OS trust changes are part of the participant script. The package uses an
isolated Python 3.12 environment and a separate, pinned measurement checkout;
the two commits are deliberately distinct. Network and TLS checks remain in
the guided workflow. The initial launcher environment may need downloading
before its first network check. An internet connection to approved package
and source repositories remains necessary unless the required caches exist.

See [participant release delivery](participant_release.md) for restricted
GitHub Release assets and the download-to-ranking workflow.

## Prepare the private ZIP

Use an exact reviewed launcher commit containing the guided script. Run the
builder from the reviewed checkout with its locked environment:

    uv run --locked --python 3.12 python scripts/build_lab_distribution.py --config LOCAL_CONFIG --tools-zip LOCAL_TOOLS_ZIP --tools-sha256 VERIFIED_TOOLS_SHA256 --target windows-x64 --launcher-commit REVIEWED_LAUNCHER_COMMIT --output LaserBench-windows-x64.zip

The configuration is the administrator-provided JSON described in
[guided measurement](lab_measure.md). The builder uses Git archive at the
explicit launcher commit, never copies the working tree, and copies only
the verified public certificate from the configuration. Keep the generated
ZIP and actual configuration in approved private lab storage, not public
GitHub releases or CI artifacts.

Prepare the tools ZIP independently from official or institution-approved
distributions. Review exact upstream versions, SHA-256/signatures, licenses,
architecture, dependencies and relocation before packaging. Preserve all
needed runtime files and license/source-offer notices, not only executables.
The tools ZIP must contain regular files with the following relative layout:

    windows-x64: uv/uv.exe, git/cmd/git.exe, git/... supporting files
    macos-arm64 or macos-x64: uv/uv, git/bin/git, git/... supporting files
    all platforms: licenses/... third-party notices

The macOS executables and supporting scripts must retain executable modes.
A copied system Git executable alone is not a relocatable Git distribution.
Archive links and unsafe filenames are rejected. The expected tools ZIP
digest must come from an independent administrator record, not an
unreviewed download. The builder does not fetch or endorse a third-party
binary, certify its authenticity, inspect binary architecture, or execute
it. Review redistribution obligations before supplying Git and uv.
The final ZIP digest is printed for trusted distribution.

## Before distribution

Use a freshly extracted package on each intended OS/architecture. Check that
the bundled Git works with HTTPS without a global Git installation and that
uv provisions a locked Python environment in user-writable storage. Test
paths with spaces, the actual lab network, a deliberately disallowed client,
cancellation, interrupted setup, and an actual Standard registration. Verify
that the existing approved measurement identity is preserved. Verify local snapshot viewing on a clean client without browser certificate
installation. Direct remote browser access is not required for this workflow. Do not bypass Gatekeeper, SmartScreen, endpoint security,
or certificate verification; obtain institution-approved signed tools and
distribution approval if required.

This is a double-click script distribution, not a signed native executable,
not a zero-download installer and not a completed distributable binary.
The packaging tests use synthetic tool fixtures; actual vetted portable
tools and target-host acceptance are separate gates.

## Apple Silicon generic tool build

For the initial native arm64 macOS pilot, the macOS portable participant
tools workflow builds a minimal Git HTTPS client from a fixed upstream
commit against the Apple SDK, verifies the fixed official uv archive's
GitHub artifact attestation, and produces a generic tools ZIP and digest.
The Git executable, HTTP(S) remote helpers, template directory, complete
corresponding Git source archive, build recipe, and tool license notices
are included. The workflow checks native architecture and rejects
non-system dynamic libraries, relocates the tools to a path with spaces,
and runs the pinned measurement checkout preflight using the packaged
tools. The checkout/preflight uses the approved measurement commit;
it does not time or register benchmarks.

Download both files from the successful reviewed workflow run; verify the
recorded digest independently and supply it to build_lab_distribution.py
with --target macos-arm64. The generic CI artifact contains no lab
configuration, real reference, certificate, credentials or measurement
results. Generate the final configured distribution privately.

The initial tool build targets macOS 13 or later, but actual compatibility
is subject to the pinned Python/dependency wheels and physical acceptance.
A successful CI build does not prove Gatekeeper acceptance, clean-machine
startup or every older macOS version. Intel macOS requires a separate
native tool build and acceptance; do not substitute arm64 executables.
