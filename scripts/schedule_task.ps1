# Register a Windows Scheduled Task that runs run_daily.ps1 every day at 04:00 local.
# Run this once. Re-run to update.

$ErrorActionPreference = 'Stop'

$TaskName = 'TFT-Analyze-Daily'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$WrapperPath = Join-Path $ProjectRoot 'scripts\run_daily.ps1'

if (-not (Test-Path $WrapperPath)) {
    throw "Wrapper not found: $WrapperPath"
}

# Prefer pwsh (PowerShell 7+) if installed, else fall back to Windows PowerShell.
$PwshExe = (Get-Command pwsh -ErrorAction SilentlyContinue)?.Source
if (-not $PwshExe) {
    $PwshExe = (Get-Command powershell -ErrorAction Stop).Source
}

$Action = New-ScheduledTaskAction `
    -Execute $PwshExe `
    -Argument "-NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$WrapperPath`"" `
    -WorkingDirectory $ProjectRoot

$Trigger = New-ScheduledTaskTrigger -Daily -At 4am

$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 10) `
    -MultipleInstances IgnoreNew

# Wake/boot policy:
#   -StartWhenAvailable: if PC is off/asleep at 04:00, the task runs as soon as
#   the PC is next available (default catch-up window: 72 hours).
#   No -WakeToRun by user request — the PC won't be force-woken at 04:00.
#   Tradeoff: if PC stays off > 72h the missed run is dropped entirely; just
#   trigger manually (Start-ScheduledTask -TaskName 'TFT-Analyze-Daily').

$Principal = New-ScheduledTaskPrincipal `
    -UserId $env:USERNAME `
    -LogonType Interactive `
    -RunLevel Limited

# Unregister an existing task with the same name to make this idempotent.
if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "Removed existing task: $TaskName"
}

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $Action `
    -Trigger $Trigger `
    -Settings $Settings `
    -Principal $Principal `
    -Description 'tft-analyze: daily MetaTFT scrape + report' | Out-Null

Write-Host "Registered scheduled task '$TaskName' to run daily at 04:00."
Write-Host "Inspect: Get-ScheduledTask -TaskName $TaskName"
Write-Host "Run now: Start-ScheduledTask -TaskName $TaskName"
Write-Host "Logs:    $ProjectRoot\logs\scheduled_run.log"
