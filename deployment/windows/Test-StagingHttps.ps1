# One bounded unauthenticated loopback HTTPS probe, after explicit staging setup.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$CertificatePath,
    [Parameter(Mandatory=$true)][string]$CertificateSha256,
    [ValidateRange(1024,65535)][int]$Port = 8443
)
$ErrorActionPreference = 'Stop'
Import-Module (Join-Path $PSScriptRoot 'StagingHost.psm1') -Force
try {
    $trusted = Test-StagingCertificate -CertificatePath $CertificatePath -ExpectedSha256 $CertificateSha256
    $curl = Join-Path $env:SystemRoot 'System32\curl.exe'
    if (-not (Test-Path -LiteralPath $curl -PathType Leaf)) {
        throw 'System curl.exe unavailable.'
    }
    $arguments = Get-StagingProbeArguments -CertificatePath $trusted -Port $Port
    $status = & $curl @arguments
    $code = $LASTEXITCODE
    # A cooperating administrator must not replace the trust file during a probe.
    $null = Test-StagingCertificate -CertificatePath $trusted -ExpectedSha256 $CertificateSha256
    $result = Get-StagingProbeResult -CurlExitCode $code -HttpStatus ([string]$status)
    $result | ConvertTo-Json -Compress
    if ($result.passed) { exit 0 }
    exit 2
} catch {
    [Console]::Error.WriteLine('Loopback probe failed; check the trusted certificate, curl and local service.')
    exit 2
}
