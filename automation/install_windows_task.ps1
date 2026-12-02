$ErrorActionPreference = "Stop"

$TaskName = "Job Hunt Finder - Daily 10 AM IST"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$Runner = Join-Path $PSScriptRoot "run_daily.ps1"

if (-not (Test-Path -LiteralPath $Runner)) {
    throw "Automation runner not found: $Runner"
}

$TimeZone = Get-TimeZone
if ($TimeZone.Id -ne "India Standard Time") {
    throw "Windows time zone is '$($TimeZone.Id)'. Set the computer time zone to 'India Standard Time' before installing the 10:00 AM IST task."
}

$PowerShell = Join-Path $PSHOME "powershell.exe"
$Action = New-ScheduledTaskAction `
    -Execute $PowerShell `
    -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$Runner`"" `
    -WorkingDirectory $ProjectRoot
$Trigger = New-ScheduledTaskTrigger -Daily -At 10:00AM
$Principal = New-ScheduledTaskPrincipal `
    -UserId "$env:USERDOMAIN\$env:USERNAME" `
    -LogonType Interactive `
    -RunLevel Limited
$Settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Hours 4) `
    -MultipleInstances IgnoreNew

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $Action `
    -Trigger $Trigger `
    -Principal $Principal `
    -Settings $Settings `
    -Description "Fetch and merge relevant job listings every day at 10:00 AM IST." `
    -Force | Out-Null

Write-Output "Registered '$TaskName' for 10:00 AM IST."
Get-ScheduledTaskInfo -TaskName $TaskName | Select-Object LastRunTime, LastTaskResult, NextRunTime
