# Windows PowerShell 5.1 and PowerShell 7. No installation or firewall changes.
Set-StrictMode -Version Latest

function Get-StagingProbeArguments {
    param(
        [Parameter(Mandatory=$true)][string]$CertificatePath,
        [Parameter(Mandatory=$true)][ValidateRange(1024,65535)][int]$Port
    )
    # -q must be the first argument: ignore user curlrc (including redirects,
    # proxies or insecure options). No credentials are transmitted.
    @('-q', '--silent', '--noproxy', '*', '--proto', '=https',
      '--connect-timeout', '2', '--max-time', '5',
      '--cacert', $CertificatePath, '--output', 'NUL',
      '--write-out', '%{http_code}', "https://127.0.0.1:${Port}/v1/board")
}

function Get-StagingProbeResult {
    param([int]$CurlExitCode, [string]$HttpStatus)
    $state = 'transport_or_tls_failed'
    if ($CurlExitCode -eq 0) {
        if ($HttpStatus -ceq '401') { $state = 'expected_authentication_required' }
        elseif ($HttpStatus -ceq '429' -or $HttpStatus -ceq '503') { $state = 'service_busy_or_limited' }
        else { $state = 'unexpected_http_status' }
    }
    [PSCustomObject]@{
        schema_version = 1
        kind = 'windows-loopback-staging-probe'
        passed = ($state -eq 'expected_authentication_required')
        state = $state
        curl_exit_code = $CurlExitCode
        http_status = if ($HttpStatus -match '^[0-9]{3}$') { $HttpStatus } else { $null }
        official = $false
        production_ready = $false
    }
}

function Test-StagingCertificate {
    param([string]$CertificatePath, [string]$ExpectedSha256)
    if ($ExpectedSha256 -cnotmatch '^[0-9a-f]{64}$') {
        throw 'Pin the full lowercase certificate-file SHA-256.'
    }
    $item = Get-Item -LiteralPath $CertificatePath -ErrorAction Stop
    if ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
        $item.Length -le 0 -or $item.Length -gt 65536) {
        throw 'Use a trusted regular certificate file, at most 64 KiB.'
    }
    $actual = (Get-FileHash -LiteralPath $item.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actual -cne $ExpectedSha256) { throw 'Certificate-file digest mismatch.' }
    $item.FullName
}

Export-ModuleMember -Function Get-StagingProbeArguments, Get-StagingProbeResult, Test-StagingCertificate
