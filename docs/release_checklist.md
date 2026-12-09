# Release and laboratory adoption checklist

This checklist separates a usable local development preview, a frozen scoring release, and a network-accessible ranking service. Passing one does not authorize the others. Status is a dated review of repository evidence, not a dynamic CI badge or a substitute for reviewing the chosen release commit.

## Development preview evidence (2026-12-09)

| Check | Observed evidence | Remaining limitation |
| --- | --- | --- |
| Standard core supplemental numerical reference | All 16 cases passed in PRs #37, #39–42; aggregate CI run 48255277999 succeeded (#43) | Synthetic discrete models; not experimental validation or complete continuum convergence |
| Cross-platform smoke and schema tests | #49 run 48262596524 succeeded | Not full-size target hardware calibration |
| Locked calibration CI | #49 run 48262596584 succeeded | No measured reference frozen by CI |
| Compatibility screening | #44 historical controls; #45 local archive preflight | Actual private archive provenance and explicit semantic approval remain separate |
| Ranking storage, authorization, backup | #47 and #48 Linux smoke logs; all five added tests in each passed | Synthetic fixtures; systemd activation not tested |
| Loopback real TLS and transport bounds | #49 run 48262596540 succeeded | No production ingress; incomplete raw framing and capacity review |
| Browser automation | #51 succeeded in Chromium job 148169120151 after correcting the managed HTML referrer policy | PR regression evidence only; target-host and cross-browser checks remain |

These identifiers identify historical CI evidence, not a release commitment. Retain the selected release commit's successful scientific summary and CI records before artifact expiry. Do not use CI durations or synthetic fixtures as reference scores.

## Gate A — local preview

- [ ] Select a clean exact commit and locked environment; verify all intended CI jobs actually exist and passed at that revision.
- [ ] Verify documented first-run command, installed package and committed lock consistency, report opening, no automatic upload and local result preservation on each target platform. Locked CI setup-only checks are not full Standard runs.
- [ ] Review full-size Standard suite results (including the short PS02 sweep) from actual target machines with recorded conditions, raw numerical validation and journals. Existing compatible archives should be reused where justified, not automatically rerun.
- [ ] Review NL02 grid refinement, OP03 error margin, and any target-platform validation failures. Record unresolved limitations explicitly.
- [ ] Check licensing, public documentation, dependency advisories and privacy; obtain maintainer review of the selected release candidate.
- [ ] Explicitly approve a preview label and distribution method. Preview indices remain provisional.

## Gate B — frozen scoring release

- [ ] Pin original reference and candidate archive SHA-256. Run [bundle preflight](ranking_preflight.md) against the target commit. Review actual historical lock and full measurement-relevant changes. A preliminary pass is not approval.
- [ ] Run the [disposable ranking rehearsal](ranking_rehearsal.md) using suitable exact-commit inputs. For cross-commit inputs, review the compatibility series separately; do not rewrite recorded provenance.
- [ ] Review representative measured runtime, native pool observation, actual power/load conditions, serial repetition policy and workload coverage. Review unavailable Auto metric separately from core eligibility. The full 1/2/4/8/auto sweep audit is not the short Standard PS02 protocol.
- [ ] Resolve release-relevant numerical limitations. Optional chemistry scoring requires its own external energy/reference review; do not include it in the 16-case core index.
- [ ] Freeze and retain the manifest required by [release review](release_review.md), including exact reference bytes, hashes, catalog, package and policy versions and documented exceptions. Pin approved compatibility commits explicitly.
- [ ] Implement or enable official scoring only after explicit maintainer approval of the frozen reference and scope. No current preview automatically becomes official. Eight-hour endurance is optional; it does not gate routine Standard scoring.

## Gate C — lab-network ranking

- [ ] Complete real browser staging, ownership isolation and lifecycle checks; record browser versions and results.
- [ ] Choose an authorized Linux staging host, dedicated identity, root-controlled installation and private state/backup paths; verify the actual [readiness checks](staging_readiness.md).
- [ ] Rehearse [systemd and retained backups](staging_operations.md) on the chosen host, including unit verification, startup, stop, failure/restart, timer firing and restore to a separate DB. Set alerting, storage, protected off-host copies, deletion reconciliation and retention policy.
- [ ] Review [deployment requirements](ranking_deployment.md) for canonical host, valid TLS, backend isolation, bounded ingress/body/connection limits, raw framing and log redaction. A loopback-only sample must not simply be forwarded or exposed.
- [ ] Validate at least two actual authorized clients, interrupted confirmation recovery, credential rotation/revocation and restored state. Restrict access to the agreed laboratory network.
- [ ] Obtain explicit lab/maintainer authorization for service identity, network exposure, data processing, operational responsibility and participant consent before deployment.

No checkbox is automatically completed by this document. Store real measurement evidence, administrator records and backup hashes privately; never commit live DBs, credentials or raw participant archives. Record the selected commit, reviewer, date, evidence digest and decision for each gate. A failed or unreviewed gate stays open. GitHub development can proceed without target hardware until the remaining task genuinely requires actual measurement data or a chosen server.

## Suggested order for first adoption

1. Review one candidate commit and CI.
2. Inspect existing Mac and Windows Standard archives with local preflight and rehearse the local ranking; repeat only measurements that cannot be reused.
3. Use a local provisional board first, with no network service required.
4. Freeze the reference only after numerical, measurement and maintainer review.
5. Rehearse a disposable loopback service on the selected Linux host; decide whether a managed network service is actually needed before enabling one.
