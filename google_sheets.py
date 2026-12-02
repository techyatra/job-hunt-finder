"""Mirror the generated workbook into a Google Sheets spreadsheet.

The sync is intentionally a workbook mirror: each Excel worksheet becomes a
Google Sheets tab and is replaced atomically at the tab-content level. The
Excel writer already performs the history merge and URL-based deduplication,
so the Google Sheet receives the same current, deduplicated view.
"""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

import config


GOOGLE_SHEETS_SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]


def _google_value(value):
    if value is None:
        return ""
    if isinstance(value, (datetime, date)):
        return value.isoformat(sep=" ") if isinstance(value, datetime) else value.isoformat()
    return value


def _worksheet_values(worksheet) -> list[list[object]]:
    return [
        [_google_value(cell.value) for cell in row]
        for row in worksheet.iter_rows()
    ]


def sync_google_sheet(workbook_path: str | Path) -> bool:
    """Mirror ``workbook_path`` into the configured Google spreadsheet.

    Returns False when the integration is disabled. Configuration or network
    errors are raised to the caller so ``run.py`` can log them without losing
    the successfully written local workbook.
    """
    if not config.GOOGLE_SHEETS_ENABLED:
        return False
    if not config.GOOGLE_SHEET_ID:
        raise RuntimeError("JOB_HUNT_GOOGLE_SHEET_ID is not configured")
    if not config.GOOGLE_CREDENTIALS_FILE.exists():
        raise FileNotFoundError(
            f"Google service-account credentials not found: {config.GOOGLE_CREDENTIALS_FILE}"
        )

    try:
        import gspread
        from google.oauth2.service_account import Credentials
        from openpyxl import load_workbook
    except ImportError as exc:
        raise RuntimeError(
            "Google Sheets sync requires gspread and google-auth; run "
            "pip install -r requirements.txt"
        ) from exc

    credentials = Credentials.from_service_account_file(
        str(config.GOOGLE_CREDENTIALS_FILE), scopes=GOOGLE_SHEETS_SCOPES
    )
    client = gspread.authorize(credentials)
    spreadsheet = client.open_by_key(config.GOOGLE_SHEET_ID)
    workbook = load_workbook(workbook_path, read_only=True, data_only=True)

    try:
        for source_sheet in workbook.worksheets:
            values = _worksheet_values(source_sheet)
            row_count = max(1, len(values))
            column_count = max(1, max((len(row) for row in values), default=1))
            try:
                target = spreadsheet.worksheet(source_sheet.title)
            except gspread.WorksheetNotFound:
                target = spreadsheet.add_worksheet(
                    title=source_sheet.title,
                    rows=row_count,
                    cols=column_count,
                )

            target.clear()
            target.resize(rows=row_count, cols=column_count)
            if values:
                target.update(values=values, range_name="A1", raw=True)
    finally:
        workbook.close()

    print(
        f"[Google Sheets] synchronized {len(workbook.sheetnames)} tabs "
        f"to spreadsheet {config.GOOGLE_SHEET_ID}"
    )
    return True
