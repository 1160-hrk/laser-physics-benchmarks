# Candidate pure Python Git adapter

The downloaded arm64 Git executable was rejected by macOS system policy even
though its ad hoc signature verified on disk. The ordinary user must not be
asked to remove quarantine or change security settings. A Developer ID
Application identity is not available to the maintainer.

This experimental adapter uses separately pinned universal Dulwich and
urllib3 wheels. It supplies only the exact Git operations required by the
already measured participant commit: HTTPS clone without checkout, first
detached checkout in an empty worktree, HEAD, clean/dirty status and committed
lock bytes. It does not implement a general Git CLI. It must reject unsupported
commands and must not fall back to system Git. The adapter verifies commit and
tree object IDs, checks actual tracked bytes and executable bits, and uses
Dulwich for index and untracked/ignore checks. This is client-side reproducibility,
not cryptographic attestation of participant behavior.

The integration job compares actual results to native Git, deliberately modifies
tracked/staged/untracked files, checks ignored results and runs the original
measurement commit's first-run preflight. The scientific dependency lock and
measurement commit are unchanged. No timing from CI is a hardware score.

This branch is a feasibility gate, not a distribution change. Only after parity
passes should the adapter be integrated into an independently provisioned tool
environment, including license notices, pure-wheel verification, isolation from
measurement environments, downloaded ZIP/Gatekeeper acceptance, full launcher
and report tests. The existing Mac and Windows archives and v4 service are not
modified. No live cutover is authorized by this test.

## Package integration candidate

The Apple Silicon tools ZIP now carries the original attestation-verified uv
release binary, the shell adapter and its two pure Python wheels, with their
license files. There is no compiled Git or HTTPS helper. Each launcher creates
a private temporary adapter environment using uv-managed Python 3.12, installs
only the included hash-pinned wheels offline, checks dependencies, and prepends
the adapter to PATH. It removes this temporary environment at exit. The
measurement environment and its existing lock are separate and unchanged.
The generic build extracts the produced ZIP at a path with spaces and uses
this same bootstrap to clone the approved measurement and run preflight.
The package builder rejects missing adapter components and native Git helpers.
The Windows path remains unchanged. Intel Mac is not a supported target.
The CI runner does not reproduce Gatekeeper treatment of browser downloads;
actual downloaded ZIP and full launcher acceptance on a Mac remain mandatory.
