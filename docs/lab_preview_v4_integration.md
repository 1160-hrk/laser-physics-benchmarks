# Participant v4 private lab preview — integration review

Review date: 2026-12-15. This is a source integration candidate, not a
public binary release, a new reference series, or approval to expose a
ranking service.

## Scope and immutable source pins

The tested Stage 92 source baseline is
`ad08e00ebe6c95c306d2366ec912d038ea2e3550`. Integrate that history
without rewriting its measurement commits. The source integration branch
adds documentation only. Keep the distributed ZIPs byte-identical; do
not rebuild them against the current main tip.

| Role | Exact commit |
| --- | --- |
| Participant v4 scored measurement | `32c3060201d32130c6cbd47bc143af89efd1868a` |
| RC2 participant launcher | `aa2749dc9783198f734f2f4a347072137f112890` |
| Combined kit's optional diagnostic measurement | `ac4933e845a48485120957db900e591dd986af14` |
| Stage 92 assembly and analysis source baseline | `ad08e00ebe6c95c306d2366ec912d038ea2e3550` |

The participant and diagnostic measurement lock SHA-256 is
`442183e9a5329884f16e09b28d01a682de1e588fe5f31b3e770d8d080ba39bb5`.
The diagnostic package pins CPython 3.12.16. The participant series retains
its existing reference, approved measurement identity, scoring weights,
explicit submission consent, and ranking service. No database migration,
service deployment, new reference, or automatic registration is proposed.
Different diagnostic measurement commits are not automatically comparable;
the Stage 89 policy is limited to its original exact Stage 87/88 contracts.

## Evidence and acceptance boundaries

- Stage 92 baseline CI: all nine workflows succeeded. Locked test run
  [49464098670](https://github.com/1160-hrk/laser-physics-benchmarks/actions/runs/49464098670)
  ran 428 tests on each target OS; Ubuntu 422 passed/6 skipped, macOS and
  Windows each 405 passed/23 skipped, zero failures. All five new kit tests
  passed on each OS. Diagnostic distribution workflow 49464098689 also
  succeeded. Hosted CI does not establish hardware performance.
- Both assembled private kit ZIPs were generated and their hashes, CRCs,
  embedded source pins, original files and executable permissions checked.
  A separate offline rehearsal replayed the real reference and candidate
  archives (12/12 metrics each) and exercised local report preservation,
  ranking display, explicit consent, retry, and duplicate handling using a
  disposable SQLite database and substituted network transport. It did not
  run the native launchers on the target OS or contact the live service.
- The operator subsequently reported the requested Mac/Windows acceptance
  checks had no problems. The supplied local ranking snapshot corroborates
  the ranking-view workflow and complete metric coverage in the displayed
  entries. This is operator-reported acceptance, not an independent record
  of every launch, timing or network test. No private snapshot, raw archives,
  hostnames, paths, configuration, ZIP contents or hardware scores are
  included in the public repository.
- Four-system optional diagnostic data were previously replayed under the
  reviewed Stage 87/88 compatibility policy; the exact-workload explorer
  was tested against all 68 comparison contracts. These data are not
  participant ranking evidence. Background applications and load can affect
  measurements; the observed repeat differences are not proof of a defect
  or of a particular causal mechanism.

## Source integration and remaining approvals

At review time main was `bec59e26e1cb083f92952f42910b041d21235a1d`,
an ancestor of the Stage 92 baseline (287 commits ahead, 0 behind;
230 changed files). The integration is intentionally a single main-targeted
review of the full accumulated history, not five independent latest-stage
merges. Preserve commit ancestry rather than squash or rebase away the
measurement commits. The earlier stacked PRs remain open for traceability
until integration is explicitly accepted. The broad historical diff is
not certified line by line by this summary.

Review the complete main-targeted diff and its own CI before merging.
The repository maintainer must approve the integration under AGENTS.md.
After approval, integrate the reviewed history without changing the pinned
measurement or launcher source used in existing packages. Retain accessible
source pins, review branch protection and repository visibility, and only
then reconcile superseded stacked PRs. Do not delete pinned branches or
private artifacts automatically.

Use the existing verified private ZIPs and their independently retained
checksums. A private lab distribution location and its access controls
require administrator approval; do not publish configured assets to this
public repository. Certificate rotation, authorized-network enforcement,
backup/restore, service lifecycle and deployment authority remain
operational responsibilities. This source PR does not verify those gates,
modify the live service, or authorize a new public release.
