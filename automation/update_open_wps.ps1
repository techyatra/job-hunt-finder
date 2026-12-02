param(
    [Parameter(Mandatory = $true)]
    [string]$TargetPath,

    [Parameter(Mandatory = $true)]
    [string]$PendingPath
)

$ErrorActionPreference = "Stop"

function Resolve-FullPath([string]$PathValue) {
    return [System.IO.Path]::GetFullPath((Resolve-Path -LiteralPath $PathValue).Path)
}

$targetFullPath = Resolve-FullPath $TargetPath
$pendingFullPath = Resolve-FullPath $PendingPath
$spreadsheetApp = $null
$applicationProgId = $null
$sourceBook = $null
$targetBook = $null
$oldAlerts = $null

try {
    # Attach to an already-open WPS or Microsoft Excel instance. Do not start a
    # second spreadsheet application because the open document owns the lock.
    foreach ($progId in @("KET.Application", "Excel.Application")) {
        try {
            $candidate = [Runtime.InteropServices.Marshal]::GetActiveObject($progId)
            if ($null -eq $candidate) {
                continue
            }
            foreach ($book in @($candidate.Workbooks)) {
                try {
                    $bookPath = [System.IO.Path]::GetFullPath([string]$book.FullName)
                    if ($bookPath.Equals($targetFullPath, [System.StringComparison]::OrdinalIgnoreCase)) {
                        $spreadsheetApp = $candidate
                        $applicationProgId = $progId
                        $targetBook = $book
                        break
                    }
                } catch {
                    # Ignore transient/unsaved documents while looking for the target.
                }
            }
            if ($null -ne $targetBook) { break }
        } catch {
            # This application is not currently running; try the next one.
        }
    }
    if ($null -eq $spreadsheetApp) {
        throw "No open WPS or Microsoft Excel instance was found."
    }

    if ($null -eq $targetBook) {
        throw "The target workbook is not open in WPS or Microsoft Excel: $targetFullPath"
    }
    if ($targetBook.ReadOnly) {
        throw "The target workbook is read-only in the spreadsheet application: $targetFullPath"
    }
    if (-not $targetBook.Saved) {
        throw "The target workbook has unsaved manual changes; leaving it untouched."
    }

    $sourceBook = $spreadsheetApp.Workbooks.Open($pendingFullPath, 0, $true)
    if ($null -eq $sourceBook) {
        throw "Could not open the pending workbook in WPS: $pendingFullPath"
    }

    $oldAlerts = $spreadsheetApp.DisplayAlerts
    $spreadsheetApp.DisplayAlerts = $false

    # Keep one target sheet so WPS never reaches zero worksheets, then rebuild
    # the open workbook from the complete pending workbook. This preserves all
    # tabs, values, formatting, hyperlinks, and the accumulated history.
    while ($targetBook.Worksheets.Count -gt 1) {
        $targetBook.Worksheets.Item($targetBook.Worksheets.Count).Delete()
    }

    $firstTarget = $targetBook.Worksheets.Item(1)
    $firstSource = $sourceBook.Worksheets.Item(1)
    $firstTarget.Cells.Clear()
    $firstTarget.Name = [string]$firstSource.Name
    $null = $firstSource.UsedRange.Copy($firstTarget.Range("A1"))

    for ($index = 2; $index -le $sourceBook.Worksheets.Count; $index++) {
        $sourceSheet = $sourceBook.Worksheets.Item($index)
        $newSheet = $targetBook.Worksheets.Add($null, $targetBook.Worksheets.Item($targetBook.Worksheets.Count))
        $newSheet.Name = [string]$sourceSheet.Name
        $null = $sourceSheet.UsedRange.Copy($newSheet.Range("A1"))
    }

    $targetBook.Save()
    Write-Output "Updated open spreadsheet ($applicationProgId): $targetFullPath"
    exit 0
}
catch {
    Write-Error $_.Exception.Message
    exit 1
}
finally {
    if ($null -ne $oldAlerts -and $null -ne $spreadsheetApp) {
        try { $spreadsheetApp.DisplayAlerts = $oldAlerts } catch {}
    }
    if ($null -ne $sourceBook) {
        try { $sourceBook.Close($false) } catch {}
    }
}
