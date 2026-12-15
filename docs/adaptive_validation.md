# Fresh-series archive and metric validation candidate

The new series does not import any previous results. Package the new
adaptive-benchmark result directory with adaptive-pack and inspect it with
adaptive-inspect using an explicit reviewed measurement commit and lock digest.
No server is started or changed by these commands. The archive contains only
manifest-listed JSON, not SQLite journals, absolute paths or executable code.
Compressed, member-count, per-member and expanded size limits are independent.
Read in memory without extracting paths, reject duplicate JSON keys and
nonfinite values, verify every member digest and global provenance.

Metric projection independently replays the search on raw trial JSON:
initial grid, valid screening values, neighbor refinement, top two finalists,
three confirmations, and best median. It ignores submitted best-confirmed
summaries. The core has 16 independent validated timings, process throughput
one, native six and memory two, for 25 metrics. Missing or incompatible
evidence invalidates only the affected metric; archive integrity, provenance,
environment drift and incompatible plan invalidate the entire submission.
The current default timeout is pinned to 1800 s for core/native/process and
300 s for memory. The CPU count bound of 1024 is a provisional resource limit,
not a claim that all such systems can be exercised.

Fresh projection comparisons use reference=1000 and ratios oriented by unit.
Each group index requires all declared metrics on both sides; otherwise
individual valid ratios and coverage remain available. No overall weighted
index is selected. Projection comparison is a library function; a future
service must compute both projections itself from approved archives, not accept
client-supplied projections. No legacy reference or live database access.

Validation establishes internal consistency of submitted evidence, not
authentication, truthful wall-clock timing or proof of every individual
process job. Raw per-job SQLite evidence is not transported in this candidate;
the existing EN02 aggregate validity contract is checked. The server API,
rate/size limits at HTTP ingress, reference freezing, partial registration,
and actual cross-platform calibration are separate next steps.

Suite revision 3 shares local and server execution eligibility for core
and native trials. Reject explicit contradictions in thread evidence,
missing or inconsistent declared FFT worker counts, and out-of-range
individual timing samples. Missing pool observations do not establish a
thread cap. Self-reported checks and timing remain unauthenticated.
