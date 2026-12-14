# Stage 87: local diagnostic ZIPs (candidate)

Keep the normal v4 participant ZIP, its roughly ten-minute benchmark,
registration and ranking server unchanged. These separate diagnostic
packages do not contain a lab endpoint, certificate, credentials or
registration launcher. They perform local Focused (15 minute target
budget) or Full (60 minute target budget) diagnostic runs and open the
local report. Actual duration and coverage require hardware acceptance.

## Package assembly

Build from a reviewed clean Git checkout with the locked Python 3.12
environment. Use the same exact measurement commit for both OS packages,
retained on an accessible public repository branch. The bootstrap is
taken from that commit, not uncommitted working files. Source is cloned
on first use and the exact commit and committed uv.lock bytes are checked
before the existing clean-checkout/package preflight. The measurement
runtime explicitly requests managed CPython 3.12.16 on both OS targets;
otherwise an existing local 3.12 patch version can prevent cross-system
comparison in the strict Advisor grouping. The initial stdlib bootstrap
and Git adapter do not time workloads and may use another 3.12 patch.
The base participant dependency lock is unchanged. The bootstrap
does not delete an existing modified checkout or stale run lock.

    uv run --locked --python 3.12 python scripts/build_diagnostic_distribution.py --target windows-x64 --repository PUBLIC_HTTPS_GIT_URL --commit REVIEWED_FULL_COMMIT --output LaserBench-Diagnostics-windows-x64.zip

For macOS arm64 supply the vetted generic portable tools archive produced
by scripts/build_macos_tools.sh and its independently recorded digest:

    uv run --locked --python 3.12 python scripts/build_diagnostic_distribution.py --target macos-arm64 --repository PUBLIC_HTTPS_GIT_URL --commit REVIEWED_FULL_COMMIT --tools-zip VERIFIED_TOOLS_ZIP --tools-sha256 VERIFIED_DIGEST --output LaserBench-Diagnostics-macos-arm64.zip

The Windows package reuses the participant's pinned official MinGit and
uv downloads, checks the archive hashes before extraction and does not
redistribute their binaries. The Windows launcher starts inbox Windows
PowerShell using its own standard module directory (within the launcher's
local environment), so inherited PowerShell 7 module paths cannot hide the
SHA-256 or archive cmdlets. No execution-policy or system setting change.
The macOS package reuses the attestation-
verified native uv and separately hash-pinned pure Python Git adapter
wheels and notices. No native Git fallback, global package installation,
administrator privileges, OS trust changes or security bypass. A trusted
administrator must verify the final ZIP digest and retained source commit.
The builder is not a signing or release-approval mechanism.

## Use

Extract the entire ZIP, double-click Start Diagnostics.cmd (Windows x64)
or Start Diagnostics.command (macOS arm64), enter a nonpersonal machine
alias, choose Focused or Full, and type START. First-time tool/runtime
and source downloads require internet access, separate from measurement
budgets. The launcher uses a dedicated .laserbench-diagnostics directory
under the user's home, isolated from participant data. The committed
checkout is retained and reused, but each run creates a fresh results
directory under runs/. A single-run lock prevents simultaneous suite
runs; if a crash leaves a stale lock, an administrator should confirm
no active process before clearing it. The local index opens after
measurement, including partial coverage. No automatic uploads or ranking
registration. Optional FFTW and MKL environments are not bundled.

## CI and acceptance

Package tests use synthetic tool fixtures and exercise consent, source
pins, archive checks, existing-lock refusal, and local-only invocation.
A separate candidate artifact workflow builds actual platform ZIPs,
extracts them into paths with spaces, and runs --setup-only, which
provisions and checks the pinned runtime but does not time workloads.
Artifacts remain development candidates, not private lab release assets.
No claim of Finder, Smart App Control, Gatekeeper or endpoint-security
acceptance from hosted CI. Actual Mac/Windows launch, full measurement,
coverage, repeatability and report review remain required. Do not bypass
security restrictions. Keep v4 participant distribution and results
unchanged.
