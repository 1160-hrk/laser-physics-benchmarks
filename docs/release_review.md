# Release-review contract (version 1)

The structural JSON Schema is schemas/results-v1.schema.json (Draft 2020-12). It covers full single-run, parallel, comparison and release-review outputs. Additive fields are allowed for v1; diagnostic and calibration-bundle manifests are separate formats, not score inputs. The schema is a structural contract, not proof of numerical validity or a security boundary. The separate schema-contract CI job uses a pinned test-only jsonschema validator; the installed runner has no new runtime dependencies. The audit command uses existing strict JSON reading and semantic checks rather than executing a JSON Schema validator.

    laserbench catalog --output results/catalog.json
    laserbench audit results/standard.json --profile standard --output results/review.json
    laserbench audit results/sweep.json --output results/sweep-review.json

The catalog lists fixed case identities, parameters, revisions, profiles and parallel protocols. Its SHA-256 covers canonical sorted compact JSON excluding the digest itself. The catalog is a description of the current installed implementation, not a frozen reference. An audit records its catalog hash and the SHA-256 of the input file. A changed algorithm, input, validation gate or timing scope requires a reviewed revision and new measurements; changing only the software version does not establish comparability. Schema version, case revision, review-policy version, catalog hash and package version are separate concepts.

## Recorded-data review

For single-job core latency select quick/standard/extended explicitly. Require all 16 current core cases, exact identity, passed numerical checks, recomputed median, one requested native thread, warm-up, and a common repetition policy (at least three repetitions for quick/standard, one for extended). Observed pool count mismatch blocks recorded-data review; unobserved pools require manual review. Chemistry is explicitly excluded pending path/reference review. Four-thread results remain useful diagnostics but are not accepted by this serial-core audit.

For parallel records require current base case and protocol, fixed target/variant scheme for sweeps, all five requested configurations (1,2,4,8,auto), and one uninterrupted uncapped segment per configuration with consistent rates and all jobs passed; endurance uses one configuration and its declared active-time budget. Warm protocols require valid startup records. A machine with fewer than eight usable CPUs can still report diagnostic/capped measurements but does not pass this particular complete-sweep review policy. Raw journals must be reviewed separately.

The recorded environment checks require a clean reported commit, Python 3.12, pinned core dependency versions, CPU/OS/architecture/RAM metadata and WSL status. This does not authenticate the commit, dependency lock, execution, power conditions, exact effective threads or hardware identity. All recorded-data checks can pass while release authorization remains blocked. CLI exit 0 means recorded-data checks passed, not official eligibility; exit 1 means one or more checks failed. Malformed inputs are rejected with an error. Ordinary compare/report remains provisional.

## Supplemental scientific checks

See [scientific reference review](scientific_review.md) for the untimed Standard reference comparisons covering all 16 core cases, Quick quantum diagnostics and unified CI evidence. A successful aggregate is a supplemental numerical gate only; it cannot satisfy calibration, provenance, frozen-reference or maintainer authorization requirements. These checks supplement, rather than replace, recorded-data audits and release approval.

## Release gates and baseline procedure

1. Complete scientific validation and representative full-size calibration; investigate chemistry path dependence and obtain external energy references before chemistry scoring.
2. Review original clean checkout commit, dependency-lock SHA-256, actual measurement conditions, versioned catalog, raw result file hashes, recorded audit and (for parallel) journal. Preserve the full evidence locally.
3. Select a reviewed M4 Pro reference per profile and measurement policy. Freeze a manifest containing release/package version, catalog and review-policy versions, exact Git commit, lock SHA-256, reference file SHA-256, workload coverage, conditions and documented validation exceptions. Never substitute a different reference without a new reference identifier and new compatible comparison.
4. Only after explicit maintainer approval implement/enable an official scoring release against that frozen manifest. Never silently promote a preview result or CI measurement. Publish neither result data nor the repository without authorization.

No frozen reference or official score is created by this change. A complete recorded-data audit is necessary for the proposed core policy, not sufficient for release. The actual scientific, provenance and authorization gates remain open.

Use the [release and laboratory adoption checklist](release_checklist.md) for the separate preview, frozen-score and network-deployment gates. No scoring release is authorized by that checklist alone.
