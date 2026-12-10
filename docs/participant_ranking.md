# Participant ranking candidate

The twelve-metric participant pilot v3 uses a separate SQLite application
ID and default database path. Reuse the existing transactional preview,
confirmation, duplicate handling, alias checks and latest-accepted-run
policy. The participant inspector is the only input to this series.
Do not open legacy/adaptive databases as participant databases. A new
reference requires all twelve valid metrics, the explicit archive digest,
and the exact approved measurement commit and dependency lock. No
historical performance data or synthetic reference may initialize a
live series.

Each metric is normalized to reference = 1000 with larger indices
meaning faster. Four groups (six scientific core latencies, four native
latencies, process throughput, memory bandwidth) use geometric means of
all their metric indices. The provisional overall index is the equally
weighted geometric mean of the four group indices. This weighting is a
design choice for a simple default leaderboard, not a universal measure
of scientific usefulness; individual categories remain available.
A missing metric means no index for its group or overall, not a zero
score. Latest accepted run replaces the visible entry; never cherry-pick
the best metrics across submissions.

Admin-only staging commands:

    laserbench participant-rank --db NEW_DB init REFERENCE_ZIP --alias Reference --commit FULL_COMMIT --lock-sha256 LOCK --reference-sha256 DIGEST
    laserbench participant-rank --db NEW_DB board --output board.json

No live service, production reference, distribution or network settings
are changed in this stage. Next integrate the participant store with
the existing HTTPS preview/confirm and browser views, then the launcher.
V3 hardware calibration and review remain mandatory before initialization.
