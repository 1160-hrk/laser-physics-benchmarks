$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Import-Module (Join-Path $root 'deployment/windows/StagingHost.psm1') -Force
function Assert-True([bool]$Condition, [string]$Message) {
    if (-not $Condition) { throw $Message }
}
$arguments = @(Get-StagingProbeArguments -CertificatePath 'C:\private dir\cert.pem' -Port 18443)
Assert-True ($arguments[0] -ceq '-q') 'curlrc must be ignored'
Assert-True ($arguments -contains '--noproxy') 'proxy exclusion required'
Assert-True ($arguments -contains 'C:\private dir\cert.pem') 'certificate path must be one argument'
Assert-True ($arguments[-1] -ceq 'https://127.0.0.1:18443/v1/board') 'exact loopback URL required'
foreach ($bad in @('-k','--insecure','-L','--location','--ssl-no-revoke','--user','--header')) {
    Assert-True ($arguments -notcontains $bad) 'unsafe probe argument'
}
Assert-True ((Get-StagingProbeResult 0 '401').passed) 'expected 401 must pass'
foreach ($status in @('200','302','403','429','503','000','arbitrary output')) {
    Assert-True (-not (Get-StagingProbeResult 0 $status).passed) 'unexpected status accepted'
}
Assert-True (-not (Get-StagingProbeResult 60 '401').passed) 'TLS error accepted'
Assert-True ((Get-StagingProbeResult 0 '503').state -eq 'service_busy_or_limited') 'busy state missing'
$tmp = Join-Path ([IO.Path]::GetTempPath()) ([Guid]::NewGuid().ToString())
New-Item -ItemType Directory -Path $tmp | Out-Null
try {
    $cert = Join-Path $tmp 'fake.pem'
    [IO.File]::WriteAllText($cert, 'synthetic hash fixture; not a certificate')
    $digest = (Get-FileHash -LiteralPath $cert -Algorithm SHA256).Hash.ToLowerInvariant()
    Assert-True ((Test-StagingCertificate $cert $digest) -eq $cert) 'valid file digest rejected'
    $rejected = $false
    try { $null = Test-StagingCertificate $cert ('0'*64) } catch { $rejected = $true }
    Assert-True $rejected 'wrong hash accepted'
    [IO.File]::AppendAllText($cert, 'changed')
    $rejected = $false
    try { $null = Test-StagingCertificate $cert $digest } catch { $rejected = $true }
    Assert-True $rejected 'changed certificate accepted'
} finally {
    Remove-Item -LiteralPath $tmp -Recurse -Force
}
foreach ($file in @('Hold-WslStaging.ps1','Test-StagingHttps.ps1','StagingHost.psm1')) {
    $tokens = $null
    $errors = $null
    $null = [System.Management.Automation.Language.Parser]::ParseFile(
        (Join-Path $root "deployment/windows/$file"), [ref]$tokens, [ref]$errors)
    Assert-True ($errors.Count -eq 0) "Parser failed: $file"
}
Write-Output 'Windows host helper argument, digest, status and syntax checks passed. No WSL or network activity.'
