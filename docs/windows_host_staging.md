# Windows host controls for WSL loopback staging

These are opt-in helpers for the already reviewed and installed WSL2 staging distribution. Never run them during controlled endurance or performance measurements. The Linux service is the existing systemd loopback HTTPS candidate; Windows is only its host. No script installs WSL, changes the firewall, creates a task, exposes LAN access or terminates WSL.

Microsoft documents that systemd services do not keep WSL alive: https://learn.microsoft.com/windows/wsl/systemd

## Foreground hold

First verify the installed distribution name/version and non-root Linux account under the authorized Windows distribution owner. Confirm that the reviewed systemd service is enabled and healthy. In a separate PowerShell window, run the foreground hold with the actual distribution/account:

    .\deployment\windows\Hold-WslStaging.ps1 -Distribution Ubuntu-24.04 -LinuxUser LINUX_ACCOUNT -InstalledDistributionConfirmed

Replace LINUX_ACCOUNT with the actual non-root account. This is a direct foreground WSL sleep invocation, not a supervisor. It does not install a missing distribution or check its existence automatically; the operator confirmation is required. An unexpected return is treated as a failed hold. Close the foreground command deliberately; stopping it need not stop other WSL activity. Do not use wsl --shutdown as routine service recovery.

## One-shot host-side health check

Copy only the trusted staging certificate (not the key) to a private Windows directory, and obtain its expected SHA-256 from a separate trusted administrator record on Linux. Use the exact trusted file and matching unprivileged port:

    .\deployment\windows\Test-StagingHttps.ps1 -CertificatePath PATH_TO_TRUSTED_CERT -CertificateSha256 FULL_LOWERCASE_SHA256 -Port 8443

The helper checks certificate-file bytes before and after a bounded curl HTTPS request to 127.0.0.1, ignores curlrc, disables proxy use, sends no credentials, does not follow redirects and never bypasses TLS validation. Expected unauthenticated HTTP 401 means the endpoint is reachable and authentication is requested. 429/503 indicates busy/admission-limited service; other responses or curl errors fail. The result is not proof of complete application health, exclusive server identity, client browser trust or LAN readiness. Certificate validation uses the Windows curl build's actual TLS backend and trusted certificate configuration; do not disable revocation or trust checks to work around a failure. See https://curl.se/docs/sslcerts.html. Do not share the TLS key or modify the system trust store just to pass the probe.

## Unattended operation gate

Run both helpers manually before creating any task. Only with authorization configure Task Scheduler under the WSL-owning Windows account, not an assumed SYSTEM identity. Use a protected reviewed script location, single-instance behavior, bounded retries and a reviewed trigger. Check sleep, reboot/logon, account policy and idle behavior on the actual host. Schedule no probes during controlled benchmarks; do not restart the distribution automatically on a transient 429/503. Systemd handles service process restart, separately from WSL lifetime. Verify the actual service and timer after host startup and rehearse recovery without overwriting the DB.

Windows CI exercises syntax, argument safety, certificate-file pin and status classification using synthetic fixtures, not actual WSL or a network server. Real TLS/service behavior is verified by separate Linux staging CI. Actual Windows-to-WSL forwarding, certificate trust, task scheduling, idle/reboot and lab network access remain host-specific gates. No approval of a new measurement revision is implied.
