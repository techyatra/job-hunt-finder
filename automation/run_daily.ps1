$ErrorActionPreference = "Continue"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$LogsDir = Join-Path $ProjectRoot "logs"
$RunScript = Join-Path $ProjectRoot "run.py"
$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$LogPath = Join-Path $LogsDir ("scheduled_task_{0}.log" -f (Get-Date -Format "yyyyMMdd_HHmmss"))

New-Item -ItemType Directory -Path $LogsDir -Force | Out-Null
Set-Location -LiteralPath $ProjectRoot

function Write-RunLog([string]$Message) {
    Add-Content -LiteralPath $LogPath -Value ("[{0}] {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss zzz"), $Message)
}

Write-RunLog "scheduled task started"

if (-not (Test-Path -LiteralPath $RunScript)) {
    Write-RunLog "ERROR: run.py was not found at $RunScript"
    exit 2
}

if (Test-Path -LiteralPath $VenvPython) {
    $Python = $VenvPython
} else {
    $PythonCommand = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($null -eq $PythonCommand) {
        Write-RunLog "ERROR: Python was not found and the project virtual environment is missing"
        exit 3
    }
    $Python = $PythonCommand.Source
}

Write-RunLog "using Python: $Python"
Write-RunLog "running: $RunScript --scheduled"

& $Python $RunScript --scheduled 2>&1 | Tee-Object -FilePath $LogPath -Append
$ExitCode = $LASTEXITCODE

Write-RunLog "scheduled task finished with exit code $ExitCode"
exit $ExitCode
