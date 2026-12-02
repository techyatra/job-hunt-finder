$ErrorActionPreference = "Stop"
$TaskName = "Job Hunt Finder - Daily 10 AM IST"

Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
Write-Output "Removed '$TaskName' if it existed."
