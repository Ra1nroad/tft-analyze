# Wrapper invoked by the Windows Scheduled Task.
# Pinning $env:Path so uv.exe is resolvable even from a non-interactive session.

$ErrorActionPreference = 'Stop'

$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
$env:PYTHONIOENCODING = 'utf-8'

$LogDir = Join-Path $ProjectRoot 'logs'
if (-not (Test-Path $LogDir)) { New-Item -ItemType Directory -Path $LogDir | Out-Null }
$LogFile = Join-Path $LogDir 'scheduled_run.log'

"$(Get-Date -Format 'o') === run start ===" | Out-File -FilePath $LogFile -Append -Encoding utf8

try {
    uv run tft-analyze run 2>&1 | Tee-Object -FilePath $LogFile -Append
    "$(Get-Date -Format 'o') === run ok ===" | Out-File -FilePath $LogFile -Append -Encoding utf8
} catch {
    "$(Get-Date -Format 'o') === run failed: $_ ===" | Out-File -FilePath $LogFile -Append -Encoding utf8
    throw
}
