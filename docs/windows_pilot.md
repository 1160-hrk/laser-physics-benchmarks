# Windows x64 pilot ZIP

For a smaller first pilot, the administrator can prepare a ZIP containing
reviewed launcher source, private lab configuration, the pinned public
certificate and two double-click commands. No third-party executables are
redistributed in this package. On first launch, Windows PowerShell downloads
the fixed official MinGit and uv release ZIPs, checks pinned SHA-256 digests,
and expands them into the extracted package's tools directory. Subsequent
launches reuse the local installation. uv provisions the locked Python
environment. The user does not need to install Python, Git or uv manually.

Build on the administrator's existing reviewed checkout:

    uv run --locked --python 3.12 python scripts/build_windows_pilot.py --config PRIVATE_CONFIG --launcher-commit REVIEWED_COMMIT --output PRIVATE_WINDOWS_ZIP

The config must include the specific authorized source IP/CIDR for the
intended Windows client. The builder does not change firewall permissions.
Keep the config and ZIP private. Verify the printed ZIP digest when
transferring the package through a trusted channel. Do not commit the
package, private network settings or certificate private key.

## Fixed tool downloads

Review the pins against the original release assets before deployment:
- MinGit 2.56.1, release v2.56.1.windows.1, x64. Official upstream:
  https://github.com/git-for-windows/git/releases
- uv 0.13.13, x64. Official upstream:
  https://github.com/astral-sh/uv/releases

The initial MinGit hash was corroborated against the Docker official image
build metadata and a release mirror; the uv hash against the Scoop package
manifest. These are candidate pins, not a completed upstream signature
or attestation verification. A mismatch stops setup. No latest resolution,
downloaded installer script, execution-policy change or OS trust change
is performed. Keep the extracted directory user-writable and trusted;
existing local tools are reused, not continuously re-attested.

## Participant release

See [participant release delivery](participant_release.md) for restricted
GitHub Release assets and the download-to-ranking workflow.

## Acceptance

Extract the entire ZIP on an authorized native Windows x64 PC and
double-click View Rankings.cmd first. It should provision the environment,
verify TLS and source CIDR, then open the local ranking without changing
the server. Start LaserBench.cmd subsequently runs the guided measurement.
First-time tool/Python downloads are extra to the approximately ten-minute
measurement allowance. Do not bypass endpoint security or Windows policy.
The first tool downloads precede the application's network admission check;
no benchmark or result transfer happens until that check succeeds.

Actual downloads, extraction, locked environment creation, full measurement
and registration on a clean Windows client still require acceptance.
Synthetic CI does not establish these results.
