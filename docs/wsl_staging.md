# Windows-hosted WSL2 staging plan

This is a **loopback-only staging procedure**, not permission to expose a laboratory service. Keep the approved measurement checkout and Windows benchmark environment separate. Finish ongoing long measurements and transfers before installing WSL, restarting Windows, changing power settings or starting the server.

## Host readiness

On the authorized Windows account that will own the distribution, inspect `wsl --version` and `wsl --list --verbose`. If WSL is absent, an authorized administrator can install Ubuntu 24.04 using `wsl --install -d Ubuntu-24.04` after measurements finish. Reboot only when safe. Confirm that the distribution is version 2 and that PID 1 is systemd (`ps -p 1 -o comm=`). If necessary, review the existing /etc/wsl.conf and enable systemd under [boot]; do not overwrite unrelated settings. A WSL shutdown affects other distributions and running jobs, so schedule it explicitly. Verify package availability, storage and institutional endpoint policy.

Keep the source installation, virtual environment, SQLite files and TLS key on the Linux filesystem, not /mnt/c, a shared NTFS directory or removable exFAT media. Keep protected off-host backup copies separately. Do not place credentials, measurements, databases or keys in Git. A WSL virtual disk is not an independent backup.

## Rehearse before using real data

Use the existing [Linux TLS staging](staging_tls.md) with synthetic records first. Install the locked core and independently pinned Gunicorn runtime in a separate environment. Use a reviewed exact source commit, a root-controlled /opt/laserbench installation, an unprivileged dedicated laserbench identity, private /var/lib/laserbench state and root-controlled /etc/laserbench/staging.env. Use the supplied systemd units only after adapting and reviewing these paths. Run systemd-analyze verify, then start the service on loopback and check HTTPS with a trusted rehearsal certificate. Use the [readiness](staging_readiness.md) and [operations](staging_operations.md) checks. A self-signed staging certificate is not a production certificate; do not disable verification or trust it globally.

The GitHub-hosted Linux CI fixture in scripts/staging_systemd_check.sh installs the exact service files and exercises real systemd startup, verified HTTPS, timer-driven backup, separate restore, rejected unsafe-key startup, recovery and restart. It uses synthetic records and a short timer override solely on a disposable runner; never run that fixture on a laboratory PC. Linux CI cannot establish WSL-specific lifecycle or network behavior.

## Private ranking data

The existing local pilot snapshot is a local-mode database. Do not simply switch it into managed mode: enable requires empty submission history. Retain it as a verified snapshot. Initialize a separate fresh database from the original pinned reference and administrator-approved series policy; enable managed mode, create individual opaque accounts, assign aliases and explicitly register reviewed original submissions through rank-member or authenticated rank-client. Never fabricate or rewrite commit/lock fields or infer participant consent. Keep original source archives and any diagnostic-wrapper derivative distinct. Verify the new board against the local preview, then test backup and recovery before using it. Do not overwrite the old snapshot or use an unreviewed series.

## Windows and WSL lifecycle

Microsoft states that systemd services alone do not keep a WSL instance alive ([systemd documentation](https://learn.microsoft.com/windows/wsl/systemd)). First test a foreground Windows invocation with the authorized distribution owner, after enabling the reviewed Linux service:

    wsl.exe -d Ubuntu-24.04 --exec /bin/sleep infinity

Keep that process open while staging; verify the service remains reachable after closing other Linux terminals, and that stopping the service or shutting down the distribution behaves as expected. This foreground hold is not a supervisor or guarantee against sleep, reboot, host policy or WSL failure. If approved, configure a Windows scheduled task under the distribution-owning account (not SYSTEM by assumption), with a single-instance policy, explicit retry policy and no arbitrary privilege escalation; use a manual trigger first. Verify actual logon/reboot and idle behavior before claiming unattended operation. Check sleep policy independently of the high-performance power plan. Do not alter automatic updates, endpoint protection or enterprise policies. Stop the staging server before controlled performance measurements if needed.

## Network gate

Start with the Linux loopback listener. Test host-side localhost access using the exact configured HTTPS origin and verified certificate; do not change the bind or firewall if forwarding does not work. See [WSL networking](https://learn.microsoft.com/windows/wsl/networking). WSL2 NAT and mirrored networking have different reachability and Windows/Hyper-V firewall behavior. Do not turn on mirrored mode, broad inbound allow rules, portproxy or LAN forwarding as part of this stage. The production design needs an authorized canonical DNS/IP, trusted TLS, reviewed bounded ingress, backend isolation, explicit allowed client network(s) and both Windows and WSL firewall validation. The loopback-only Gunicorn candidate is deliberately not a LAN configuration.

## Target-host acceptance

- Verify WSL version, systemd, filesystem and root-controlled installation after the long benchmark completes.
- Use synthetic data to test readiness, TLS trust/rejection, service stop/start, timer firing and separate restore on the actual WSL host.
- Verify Windows-to-WSL localhost access, foreground hold and deliberate Windows reboot/logon behavior. Test shutdown during a pending preview; verify no unauthorized committed writes.
- Initialize a separate managed ranking store from the approved private reference/series; review owner mapping and verify the existing scores.
- Obtain separate laboratory network authorization and review ingress/transport controls before configuring any listener reachable by other PCs.
- Test two authorized clients and backup retention/off-host recovery; record monitoring, service owner and incident procedure.

No host has been installed, scheduled task created or network opened by this document. The measurement commit and scoring contract remain unchanged.
