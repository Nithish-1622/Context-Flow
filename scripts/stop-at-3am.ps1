[CmdletBinding()]
param(
    [switch]$Shutdown,
    [int]$StopHour = 3,
    [int]$StopMinute = 0
)

$now = Get-Date
$target = Get-Date -Hour $StopHour -Minute $StopMinute -Second 0
if ($target -le $now) {
    $target = $target.AddDays(1)
}

$waitSeconds = [Math]::Max(0, [int]($target - $now).TotalSeconds)
Write-Host "Deadline: $($target.ToString('yyyy-MM-dd HH:mm:ss'))"
Write-Host "Waiting $waitSeconds seconds. This script does not stop unrelated processes."
Start-Sleep -Seconds $waitSeconds

Write-Host "Deadline reached. Signal the current development process here if configured."
if ($Shutdown) {
    $confirm = Read-Host "Type SHUTDOWN to power off this computer"
    if ($confirm -ceq "SHUTDOWN") {
        Stop-Computer -Force
    } else {
        Write-Warning "Shutdown cancelled because confirmation did not match."
    }
} else {
    Write-Host "Shutdown skipped. Re-run with -Shutdown only when you explicitly want that behavior."
}
