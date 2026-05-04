# Remove the TFT-Analyze-Daily scheduled task.

$ErrorActionPreference = 'Stop'
$TaskName = 'TFT-Analyze-Daily'

if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "Unregistered task: $TaskName"
} else {
    Write-Host "Task not found (already removed): $TaskName"
}
