# Daily automation

`run_daily.ps1` runs the project with the local virtual-environment Python and
writes a separate log file under `logs/`. A failure in one job source is handled
by `run.py`; the scheduled wrapper preserves the final Python exit code.

Install or repair the Windows task from PowerShell in the project directory:

```powershell
Set-Location D:\job-hunt-finder
PowerShell -ExecutionPolicy Bypass -File .\automation\install_windows_task.ps1
```

The task is configured for every day at 10:00 AM India Standard Time. The
computer must use the Windows time zone named `India Standard Time`.

The local workbook is written to `output\Job_Matches.xlsx`. If WPS locks that
file, `run.py` first writes a `Job_Matches.pending_*.xlsx` recovery workbook.
For a saved workbook already open in WPS or Microsoft Excel, it then uses the
corresponding spreadsheet COM automation interface (`KET.Application` or
`Excel.Application`) to refresh the open tabs in place. If the open workbook
has unsaved manual edits, the live update is intentionally skipped so those
edits are not overwritten; the pending workbook remains available until the
user saves/closes the spreadsheet application.
