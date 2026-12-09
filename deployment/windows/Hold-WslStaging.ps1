# Explicit foreground hold only. Run as the authorized WSL distribution owner,
# after finishing benchmarks and confirming the distribution is already installed.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')][string]$Distribution,
    [Parameter(Mandatory=$true)][ValidatePattern('^[a-z_][a-z0-9_-]{0,31}$')][string]$LinuxUser,
    [Parameter(Mandatory=$true)][switch]$InstalledDistributionConfirmed
)
$ErrorActionPreference = 'Stop'
if (-not $InstalledDistributionConfirmed -or $LinuxUser -ceq 'root') {
    throw 'Confirm an existing distribution and use a non-root Linux account.'
}
$wsl = Join-Path $env:SystemRoot 'System32\wsl.exe'
if (-not (Test-Path -LiteralPath $wsl -PathType Leaf)) { throw 'WSL unavailable.' }
# Direct invocation: no shell evaluation, sudo, background install, automatic
# restart loop, or termination of other distributions or computation jobs.
& $wsl --distribution $Distribution --user $LinuxUser --exec /bin/sleep infinity
$code = $LASTEXITCODE
# An unexpected successful return also ends the hold. A supervisor must not
# interpret it as evidence that the service is still available.
if ($code -eq 0) { exit 2 }
exit $code
