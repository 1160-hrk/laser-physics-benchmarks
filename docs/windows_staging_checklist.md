# Integrated Windows-hosted staging checklist

Keep benchmark clients on the separately approved **measurement** revision. Server administration uses a reviewed **deployment** revision, which need not be the measurement revision. Never approve additional measurement commits automatically when updating server code.

This checklist is an index to the existing reviewed-candidate procedures, not an installation script. Do not start during controlled endurance measurements. Confirm authorization for installing WSL and using the host. No LAN access is authorized by this document.

| Gate | Procedure | Evidence to retain |
| --- | --- | --- |
| 1. Host | [WSL2 staging plan](wsl_staging.md): install Ubuntu 24.04 only after measurements and transfers finish; verify WSL2, systemd and Linux filesystem | Local version, capacity, permissions and host policy checks |
| 2. Synthetic deployment | [Linux TLS staging](staging_tls.md), [readiness](staging_readiness.md), [systemd operations](staging_operations.md) | Exact deployment revision, locked environment, HTTPS trust/rejection, service start/stop/recovery, timer and separate restore |
| 3. Windows host | [Windows helpers](windows_host_staging.md): test explicit foreground hold and trusted loopback HTTPS probe | Actual WSL lifecycle, exact origin, verified certificate, idle/reboot behavior |
| 4. Private state | [Managed DB bootstrap](staging_bootstrap.md): use the administrator-approved reference and series digests | Verified empty managed store, unchanged reference/series, retained original local-mode snapshot |
| 5. Controlled enrollment | [Leaderboard](leaderboard.md), [managed deployment](ranking_deployment.md): issue individual credentials and assign machine aliases; explicitly register authorized original results | Owner mapping, comparison with local preview, backup and restore |
| 6. LAN authorization | Obtain institutional approval and review ingress, DNS/IP, TLS, firewall, resource bounds and access control | Approved network design and actual two-client acceptance checks |

Stop at a failed gate. Do not disable TLS verification, endpoint protection or institutional policy. Keep private inputs and credentials outside Git. Do not use the disposable hosted systemd CI fixture as an installation tool. Until the actual host tests pass, neither unattended operation nor production networking is established.

For participant onboarding, use [local preview quick start](local_preview.md) at the exact approved measurement revision. Network enrollment is a separate opt-in step. Official scoring remains a separate approval gate.
