# Design decision log

Initial proposed decisions (2026-12-08). Subject to maintainer review.

| ID | Decision | Rationale / limitation |
| --- | --- | --- |
| D001 | Personal private repository first; organization transfer preferred if lab adopts it | One canonical history; organization policy and permissions must be reviewed before transfer |
| D002 | Python 3.12 + uv + NumPy/SciPy reference, optional PySCF | Portable installation and reproducibility; native library differences remain |
| D003 | Double precision reference | Avoid misleading speedups from reduced precision |
| D004 | Stable case revisions and fixed workloads | Prevent incomparable scores after algorithm or size changes |
| D005 | Isolated worker processes and explicit thread policy | Prevent oversubscription; capture actual software environment |
| D006 | Numerical validation gates all scores | Prevent speed at expense of physical accuracy |
| D007 | Raw JSON primary, derived reports | Reanalysis without rerun; preserve provenance |
| D008 | Separate latency, throughput, optimized backend and endurance | Different metrics answer different research questions |
| D009 | No automatic public uploads, personal paths or lab-specific unpublished input | Privacy and research IP |
| D010 | CI validates correctness, not hardware rankings | Shared/cloud runners are not controlled benchmark systems |
| D011 | 10% Windows throughput is a review trigger | Availability, RAM, energy and stability determine practical value |
| D012 | No global aggregate across differing case sets | Avoid biased scores when dependencies or memory limits differ |
| D013 | Calibrate sizes before release, freeze afterwards | Initial runtime estimates are not measurements |
| D014 | English repository documentation | Supports international collaboration and future organization ownership; maintainer may revise |

| D015 | Preserve PS01 cold-start workload; add PS02 warm-worker throughput | Process launch dominated preview sweeps; measure reusable-worker numerical workload separately, with identical batch scheduling and explicit startup cost. QD02 adds a heavier independent workload. |

| D016 | Keep instrumented chemistry phase timings separate from CH01/CH02 scores | Observe actual kernel method calls with nested wall/CPU timers, retain original validation, and label the diagnostic timing scope. Instrumentation perturbs timing and cannot prove native-library causality. |

| D017 | Vary chemistry memory budget and process lifecycle in an unscored diagnostic before revising CH cases | Observed AO cache/storage path differences can confound CPU comparisons. Preserve original results and validate each new diagnostic iteration; memory estimates are heuristic. |

| D018 | Add fixed Extended core candidates without changing existing profiles | Scale dimensions and discretization while retaining the models and gates; defer larger chemistry and parallel profiles until their outstanding calibration questions are resolved. Full-size validity and practical resource costs require actual measurements. |

| D019 | Separate structural schema, recorded-data review and release authorization | Version and hash a workload catalog, audit compatible core records without issuing official scores, and keep frozen reference/provenance/scientific sign-off as explicit release gates. |

| D020 | Fix Standard chemistry at 2048 MB in revision 3 and gate comparisons on observed integral paths | Both measured platforms had stable cached AO and ndarray MP2 paths at 2048/4096 MB, unlike the reused macOS worker at 1024 MB. Preserve Quick/Smoke and historical results; record lightweight per-call metadata, reject unstable or incompatible paths for provisional comparison, and retain all raw times. Independent references and ordinary r3 calibration remain required. |

| D021 | Standard-first local suite; optional endurance and chemistry | Prioritize ease of use for lab members. Retain existing case identities, shorten the routine sweep using existing QD02 Quick PS02 and distinct physical/logical worker options, preserve full calibration tools. No eight-hour requirement for ranking. Runtime goals are not validated yet. |

| D022 | Derive operational guidance separately from hardware ranking | Compare one and up to four requested native threads for three representative BLAS/LAPACK/FFT workloads; use smallest tested process count within 5% of maximum valid QD02 Quick throughput. Label unmeasured strategies and unknown effective concurrency, preserve raw observations, and do not extrapolate a global optimum. |

| D023 | Version EN02 resource monitoring separately from throughput | Observe actual interpreter using private ready PID and verified ancestry, not the Windows venv launcher. Missing observations remain null; no exported PID. Preserve numerical identity and historical throughput; require a fresh journal for monitor v2. Short Windows recheck before optional eight-hour run. |

| D024 | Revise only Extended NL02 to a 16384-point candidate | The 32768-point r1 failed existing gates on both machines. Local exploratory 16384-point/2000-step and 4000-step runs agree within 3.97e-8; unchanged thresholds and physical parameters. Do not claim a root-cause fix or full continuum convergence. Preserve Standard identities; require target-platform validation. |

| D025 | Build a local leaderboard preview before deploying a server | Pin an explicit reference bundle SHA-256, compare exactly matching recorded commits and locks with complete Standard core coverage, and keep the Auto throughput rank separate. Optional chemistry, tuning and endurance do not affect core ranking. Treat results as self-reported and provisional; no automatic uploads, official release or server deployment. |

| D026 | Explicit reviewed commit compatibility within a pinned local ranking series | Default to exact recorded commit match; permit cross-commit comparison only with a separately pinned administrator policy fixing the reference bundle, lock and approved commit list. Preserve per-entry provenance and current numerical identity checks. Never infer compatibility solely from version labels or submitted metadata. |

| D027 | Persist validated ranking projections before exposing a web service | A local SQLite database pins its reference, compatibility policy and ranking contract. Keep original ZIPs separately; retain only whitelisted metadata and measured medians/throughput. Best core run per alias selects all displayed indices from that same run; preserve history and permit administrator deletion. No participant authentication, policy migration or deployment in this stage. |

| D028 | Read-only loopback browser dashboard before network deployment | Reuse the validated local ranking store and separate upload/authentication from display. Bind only to 127.0.0.1, restrict Host, escape HTML, suppress request logs, and expose no writes. The standard-library viewer is not a production network service. |

| D029 | Explicit local ZIP preview and consent before registration | Keep the dashboard read-only by default. Opt-in import uses bounded memory-only ZIP input, same-origin POST, a form token, a single-use expiring preview ticket, the full stored projection and transactional revalidation. No network deployment, participant identity or authorization is implied. |

| D030 | Managed ranking ownership before enabling remote writes | Upgrade only empty local stores to a distinct schema version; provision opaque participant IDs and random revocable bearer credentials, store credential hashes only, and require administrator-assigned machine aliases. Authenticate and check ownership within mutation transactions; reject legacy local writes in managed mode. No filesystem access for untrusted participants and no live network service yet. |

| D031 | Authenticate the API and separate transfer consent from registration consent | Keep the prototype loopback-only; require a bearer credential for all routes, bounded ZIP input, a short-lived credential-bound single-use preview, and transactional authorization rechecks. Client refuses plaintext non-loopback origins and redirects, prompts before transmitting the full archive and again before registration. No production listener or public deployment. |

| D032 | Share API dispatch with an HTTPS-only WSGI deployment adapter | Keep development HTTP listeners loopback-only. Require explicit Host and trusted WSGI HTTPS scheme; single process and single in-flight request with bounded global request admission. No new benchmark dependencies; select and pin server software separately, validate TLS and raw HTTP controls on staging before network access. |

| D033 | Read-only authenticated browser sessions separate from API bearer credentials | Reuse escaped ranking views; issue bounded process-local hashed session tokens in host-only Secure HttpOnly SameSite cookies. Recheck active credentials on requests, enforce same-origin login/logout and logout form tokens, restrict full history to owners. Keep measurement mutations in the explicit CLI API and require real browser/TLS staging before deployment. |

| D034 | Verified administrator snapshots and non-overwriting recovery | Use SQLite online backup to include committed WAL state, validate the stored contract and integrity, and pin the standalone snapshot SHA-256. Restore only to a new path and explicitly switch service configuration after reviewing restored ownership, deletion and credential state. No automatic live replacement, backup upload or retention policy. |

| D035 | Use the existing locked uv environment and benchmark suite for first-run onboarding | One cross-platform command after Git/uv setup; verify clean checkout and recorded package provenance, preserve exit status and raw data, provide an offline report index. No automatic Git update, global installation, power-setting changes or result transfer. |

| D036 | Rehearse ranking operations against existing measurements without repeating calculations | Use two digest-pinned compatible Standard inputs in a disposable managed database with ephemeral credentials and loopback HTTP. Optional explicitly allowed legacy diagnostic wrapper conversion retains original manifest/member bytes and both ZIP hashes. No real data in CI, production database changes, reference approval or network deployment. |

| D037 | Test real TLS with a separately installed Gunicorn runtime before lab access | Pin the direct server dependency separately from benchmark uv.lock; loopback-only single-worker TLS configuration and disposable synthetic HTTPS CI. No network deployment, full server dependency hash lock or production hardening approval. |

| D038 | Supplement recorded validation with an untimed quantum reference review | Explicit sine eigenvectors independent of the production DST implementation, density block construction, full Standard comparisons and Quick tolerance refinement. Preserve the numerical workload and existing gates; independent implementation is not independent experimental physics. No timings, release approval or new score. |

| D039 | Separate local preview, official scoring and network deployment gates | The 16-case Standard supplemental reference checks and CI evidence do not authenticate target measurements. Reuse compatible private archives where justified; freeze a baseline only after explicit review. Optional long endurance and network deployment need not block a local preview. |

| D040 | Retain verified backup generations without automatic deletion | Limit local generations and flag older candidates, preserve earlier snapshots on ordinary failure, require private off-host copies and explicit retention review. Systemd units are staging candidates, not installed or approved services. |

| D041 | Opt-in unauthenticated lab ranking | Permit explicit open-lab HTTPS mode on the existing managed schema, with no remote deletion and no participant identity claims. Keep managed mode as default, retain ownership and score records, create disabled internal ownership only for new aliases, preserve consent and validation gates. Supersedes D031 and D033 only for the explicit open mode. Network exposure is a separate approval gate; see docs/open_lab_ranking.md. |

Add new decisions with context, alternatives and consequences. Do not silently rewrite accepted historical decisions; supersede explicitly.
