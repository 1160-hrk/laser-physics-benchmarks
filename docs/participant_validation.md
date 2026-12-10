# Short participant evidence replay (calibration only)

The short pilot can now be packaged and independently replayed before
integrating a fresh ranking series. No official score or live server
change is made. On a reviewed checkout:

    laserbench participant-pack RUN_DIRECTORY --output pilot.zip
    laserbench participant-inspect pilot.zip --commit MEASUREMENT_COMMIT --lock-sha256 LOCK_SHA256 --output projection.json

The archive includes the finalized participant report and allowlisted
raw trial JSON, no SQLite, HTML, logs or absolute paths. Reuse the
existing compressed/member/expanded limits and digest/JSON checks.
The inspector pins measurement commit, lock, environment, CPU scope,
fixed catalog inputs and plan. Core medians, native and memory trials,
and fixed QD02 process job evidence are checked; the complete grid and
two strongest valid screen candidates (and the deterministic near-best
smaller resource contender for native/memory) are replayed, requiring three
independent confirmations. Summary scores and claimed winners are
ignored. Missing/invalid measurements make that metric unavailable;
diagnostic confirmations may still be retained. No partial metric is
rank eligible. Initial process memory admission remains self-reported
and is checked for internal consistency. Clock authenticity, actual
thread residency and correctness of reported errors are not proven.

Pilot-v3 pins seven core repeats, three native repeats per launch,
and timeout-only first-core retry evidence. The shared plan and finalist
functions prevent local/replay policy divergence. Prior pilot versions
are not accepted. A report
from another reviewed measurement commit may be inspected explicitly
provided it used the same protocol; never pool different commits in
one ranking. Hardware calibration remains the gate before freezing a
participant ranking contract.
