# Open lab ranking (opt-in)

The HTTPS adapter defaults to managed mode. An administrator may explicitly set
`LASERBENCH_RANKING_MODE=open-lab` in the root-controlled service environment.
No schema conversion, score recalculation, credential issuance or series approval
is needed. Existing records, account ownership and reference remain unchanged.
The Gunicorn staging listener remains IPv4 loopback only. This flag does not
authorize LAN exposure, change TLS trust, or install a network listener.

In open-lab mode, / and /machine are read-only views without sign-in or cookies.
Any caller reaching the HTTPS endpoint can read the ranking and measurement
history, choose an alias and submit a compatible Standard archive using:

    laserbench rank-client --server https://127.0.0.1:8443 --anonymous board
    laserbench rank-client --server https://127.0.0.1:8443 --anonymous submit benchmark.zip --alias MyMachine

Trust the configured certificate through the platform or an explicit trusted
CA file. No disabled verification. SEND and REGISTER confirmations remain.
All remote DELETE requests are rejected, including those bearing existing
participant credentials. The local administrator retains rank-admin remove.
The unauthenticated health probe must expect HTTP 200 instead of 401.
Do not use the managed-only Windows probe helper as an open-mode health gate.

The same bounded archive validation, compatibility policy, alias spelling,
machine metadata checks, reference reservation, duplicate detection, global
request limits and record limits remain. Preview tickets are random, short-lived,
single-use capabilities; the open endpoint does not authenticate submitters.
Anyone reaching the endpoint can impersonate an existing machine with matching
metadata or submit fabricated scores. Existing assigned aliases do not imply
ownership enforcement in open mode. Do not use for competitive or public
untrusted submissions. The full original archive is still transferred with
explicit consent and only the whitelisted projection is retained.

For new aliases the existing ownership trigger requires an owner. The service
creates a reserved inactive internal participant record with a random discarded
secret hash and assigns new aliases transactionally at confirmation. This is
not a usable account and does not grant any remote administrative permissions.
The reserved account consumes one account slot and new aliases consume alias
slots. Existing ownership records are untouched. Switching back to managed mode
restores its authorization rules, retaining all results; new open-mode aliases
remain under the inactive internal owner and cannot be submitted to by normal
managed users until a separately reviewed administrative reassignment mechanism
is available. Open-mode history is self-reported and should not be interpreted
as having been authenticated merely because the service mode changed.

Before any installation, test the exact candidate with synthetic data and
review the access boundary. Back up and verify the existing database before
changing the service environment. Never publish private archives or credentials
in Git. Reverting the mode to managed (or removing the variable) and restarting
restores authentication; all registrations remain. LAN ingress, network
authorization, TLS renewal and independent backup retention remain separate.
