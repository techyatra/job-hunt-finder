"""
Writes/merges this run's results into the single persistent Excel file
(config.OUTPUT_FILE). On first run it creates the file; on every later run
it loads the existing one and merges:
  - a job already in the sheet keeps its Date Added and Applied? values,
    and its other fields (Posted Date, Apply Link, Match %, ...) are
    refreshed from this run if the job was found again
  - a job not seen before is appended with Date Added = today
  - a job not re-found today, but not yet Applied and not too old, is kept
    as-is (so the tracker accumulates history instead of losing it)
  - un-applied jobs older than config.MAX_TRACKED_AGE_DAYS are dropped
Run_Summary is append-only: every run adds a new block of rows rather than
replacing the sheet.
"""

from __future__ import annotations

import subprocess
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font
from openpyxl.worksheet.worksheet import Worksheet

import config
from job_utils import IST, job_identity, now_ist

_LINK_COL = config.SHEET_COLUMNS.index("Apply Link") + 1
_MATCH_COL_NAME = "Match %"
_DATE_ADDED_COL_NAME = "Date Added"
_APPLIED_COL_NAME = "Applied?"
_APPLY_ELIGIBILITY_COL_NAME = "Apply Eligibility"


def _write_apply_link(cell, link: object) -> bool:
    """Write a real external hyperlink that Excel and WPS can follow.

    Keeping the visible URL and the hyperlink target identical makes the
    workbook easy to audit.  The explicit font also keeps links visibly
    clickable after the workbook is copied into an already-open WPS/Excel
    instance through the COM update helper.
    """
    value = str(link or "").strip()
    parsed = urlsplit(value)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        return False

    cell.value = value
    cell.hyperlink = value
    cell.style = "Hyperlink"
    cell.font = Font(color="0563C1", underline="single")
    return True


def latest_pending_output(output_path: str | Path) -> Path | None:
    """Return the newest lock-recovery workbook if it is newer than output."""
    output = Path(output_path)
    candidates = sorted(
        output.parent.glob(f"{output.stem}.pending_*{output.suffix}"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    if not candidates:
        return None
    if output.exists() and candidates[0].stat().st_mtime <= output.stat().st_mtime:
        return None
    return candidates[0]


def update_open_wps_workbook(pending_path: str | Path, output_path: str | Path) -> bool:
    """Refresh an already-open WPS workbook from a completed pending workbook.

    WPS holds a Windows file lock, so openpyxl cannot overwrite the file on
    disk.  The PowerShell helper uses WPS's KET.Application COM interface to
    replace the open workbook's tabs in-place.  It refuses to touch a workbook
    with unsaved manual edits.
    """
    helper = config.REPO_ROOT / "automation" / "update_open_wps.ps1"
    if not helper.exists():
        print(f"[excel_writer] WPS live-update helper is missing: {helper}")
        return False

    command = [
        "powershell.exe",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(helper),
        "-TargetPath",
        str(output_path),
        "-PendingPath",
        str(pending_path),
    ]
    try:
        completed = subprocess.run(
            command,
            cwd=str(config.REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"[excel_writer] WPS live update could not run: {exc}")
        return False

    output = "\n".join(part for part in (completed.stdout, completed.stderr) if part).strip()
    if output:
        print(output)
    return completed.returncode == 0


def _read_existing_rows(ws: Worksheet) -> dict[str, dict]:
    """Read an existing sheet into {job_identity: {column_name: value}}."""
    if ws.max_row < 1:
        return {}
    headers = [c.value for c in ws[1]]
    rows: dict[str, dict] = {}
    for raw_row in ws.iter_rows(min_row=2, values_only=True):
        if not raw_row or not any(raw_row):
            continue
        record = {h: v for h, v in zip(headers, raw_row) if h}
        title = str(record.get("Job Title") or "")
        company = str(record.get("Company") or "")
        if not title and not company:
            continue
        record.setdefault(_DATE_ADDED_COL_NAME, "")
        record.setdefault(_APPLIED_COL_NAME, "")
        rows[job_identity(company, title, str(record.get("Apply Link") or ""))] = record
    return rows


def _is_applied(record: dict) -> bool:
    return str(record.get(_APPLIED_COL_NAME) or "").strip().lower() in ("y", "yes", "applied")


def _parse_date_added(value) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.strptime(str(value).strip(), "%d-%m-%Y").replace(tzinfo=IST)
    except ValueError:
        return None


def _is_too_old(record: dict) -> bool:
    added = _parse_date_added(record.get(_DATE_ADDED_COL_NAME))
    if added is None:
        return False
    age_days = (now_ist() - added).days
    return age_days > config.MAX_TRACKED_AGE_DAYS


def _apply_eligibility(record: dict) -> str:
    """Return a safe, user-reviewable application eligibility label."""
    if _is_applied(record):
        return "Already applied"

    source = str(record.get("Source") or "").strip().casefold()
    allowlisted = {
        str(name).strip().casefold() for name in config.ASSISTED_APPLY_SOURCES
    }
    try:
        match_pct = float(record.get(_MATCH_COL_NAME) or 0)
    except (TypeError, ValueError):
        match_pct = 0

    if source in allowlisted and match_pct > config.ASSISTED_APPLY_MIN_MATCH_PCT:
        return "Review required - manual submit"
    return "Not eligible for assisted apply"


def merge_sheet_rows(existing: dict[str, dict], fresh_rows: list[dict]) -> list[dict]:
    """Combine history with this run's fresh rows. fresh_rows have no
    Date Added/Applied? set yet — those get filled in here."""
    today = now_ist().strftime("%d-%m-%Y")
    merged: dict[str, dict] = dict(existing)

    for row in fresh_rows:
        key = job_identity(
            str(row["Company"]), str(row["Job Title"]), str(row.get("Apply Link") or "")
        )
        prev = merged.get(key)
        row = dict(row)
        if prev:
            row[_DATE_ADDED_COL_NAME] = prev.get(_DATE_ADDED_COL_NAME) or today
            row[_APPLIED_COL_NAME] = prev.get(_APPLIED_COL_NAME) or ""
        else:
            row[_DATE_ADDED_COL_NAME] = today
            row[_APPLIED_COL_NAME] = ""
        merged[key] = row

    fresh_keys = {
        job_identity(str(r["Company"]), str(r["Job Title"]), str(r.get("Apply Link") or ""))
        for r in fresh_rows
    }
    out = []
    for key, record in merged.items():
        if key not in fresh_keys and not _is_applied(record) and _is_too_old(record):
            continue  # drop stale, un-applied history rows
        record[_APPLY_ELIGIBILITY_COL_NAME] = _apply_eligibility(record)
        out.append(record)
    return out


def _write_sheet(ws: Worksheet, rows: list[dict]) -> None:
    ws.append(config.SHEET_COLUMNS)
    for cell in ws[1]:
        cell.font = Font(bold=True)

    def sort_key(r: dict):
        return r.get(_MATCH_COL_NAME) if isinstance(r.get(_MATCH_COL_NAME), (int, float)) else 0

    for row in sorted(rows, key=sort_key, reverse=True):
        values = [row.get(col, "") for col in config.SHEET_COLUMNS]
        ws.append(values)
        link = row.get("Apply Link")
        if link:
            cell = ws.cell(ws.max_row, _LINK_COL)
            if not _write_apply_link(cell, link):
                print(f"[excel_writer] Ignoring invalid Apply Link: {link!r}")

    widths = [38, 24, 20, 16, 16, 14, 45, 35, 10, 14, 28, 10, 30]
    for idx, width in enumerate(widths[: len(config.SHEET_COLUMNS)], start=1):
        ws.column_dimensions[ws.cell(1, idx).column_letter].width = width


def write_results(
    results_by_source: dict[str, list[dict]],
    raw_counts: dict[str, int],
    kept_counts: dict[str, int],
    output_path: str,
    existing_path: str | Path | None = None,
) -> tuple[dict[str, dict[str, int]], Path]:
    """
    results_by_source: {source_name: [row_dict, ...]} — this run's fresh,
    filtered, deduped rows (as produced by job_utils.job_to_row), WITHOUT
    Date Added/Applied? set — merge_sheet_rows fills those in.
    Returns ({source: {"new": n, "total_in_sheet": n}}, saved_path).
    """
    out_file = Path(output_path)
    source_file = Path(existing_path) if existing_path else out_file
    existing_wb = None
    if source_file.exists():
        try:
            existing_wb = load_workbook(source_file)
        except Exception as exc:  # noqa: BLE001
            print(f"[excel_writer] Could not read existing {source_file} ({exc}) — starting fresh.")

    wb = Workbook()
    wb.remove(wb.active)

    all_rows: dict[str, dict] = {}
    stats: dict[str, dict[str, int]] = {}

    # A source can be temporarily blocked, time out, or legitimately return
    # zero matches.  Keep its existing sheet in that case instead of treating
    # the missing fresh list as permission to delete the source's history.
    existing_sources: list[str] = []
    if existing_wb is not None:
        existing_sources = [
            name for name in existing_wb.sheetnames
            if name not in {config.ALL_JOBS_SHEET, config.TOP_MATCHES_SHEET, config.SUMMARY_SHEET}
        ]
    source_names = list(dict.fromkeys([*results_by_source.keys(), *existing_sources]))

    for source in source_names:
        fresh_rows = results_by_source.get(source, [])
        existing_rows = {}
        if existing_wb is not None and source in existing_wb.sheetnames:
            existing_rows = _read_existing_rows(existing_wb[source])

        merged_rows = merge_sheet_rows(existing_rows, fresh_rows)
        ws = wb.create_sheet(source[:31])
        _write_sheet(ws, merged_rows)

        new_count = sum(
            1 for r in merged_rows
            if job_identity(str(r["Company"]), str(r["Job Title"]), str(r.get("Apply Link") or ""))
            not in existing_rows
        )
        stats[source] = {"new": new_count, "total_in_sheet": len(merged_rows)}
        for row in merged_rows:
            key = job_identity(
                str(row["Company"]), str(row["Job Title"]), str(row.get("Apply Link") or "")
            )
            all_rows[key] = row

    all_ws = wb.create_sheet(config.ALL_JOBS_SHEET)
    _write_sheet(all_ws, list(all_rows.values()))

    top_rows = [r for r in all_rows.values() if isinstance(r.get(_MATCH_COL_NAME), (int, float)) and r[_MATCH_COL_NAME] >= config.TOP_MATCHES_MIN_SCORE]
    top_rows = sorted(top_rows, key=lambda r: r[_MATCH_COL_NAME], reverse=True)[: config.TOP_MATCHES_SIZE]
    top_ws = wb.create_sheet(config.TOP_MATCHES_SHEET)
    _write_sheet(top_ws, top_rows)

    summary_ws = wb.create_sheet(config.SUMMARY_SHEET)
    summary_ws.append(config.SUMMARY_COLUMNS)
    for cell in summary_ws[1]:
        cell.font = Font(bold=True)
    if existing_wb is not None and config.SUMMARY_SHEET in existing_wb.sheetnames:
        old_ws = existing_wb[config.SUMMARY_SHEET]
        old_headers = [cell.value for cell in old_ws[1]]
        has_kept_column = "Relevant Jobs Kept" in old_headers
        for old_row in old_ws.iter_rows(min_row=2, values_only=True):
            if old_row and any(old_row):
                values = list(old_row)
                if not has_kept_column and len(values) >= 5:
                    # Migrate workbooks created before Relevant Jobs Kept was
                    # added: [date, source, raw, new, total] becomes
                    # [date, source, raw, kept, new, total].
                    values = [values[0], values[1], values[2], "", values[3], values[4]]
                summary_ws.append(values)
    run_stamp = now_ist().strftime("%d-%m-%Y %H:%M")
    for source, raw_count in raw_counts.items():
        source_stats = stats.get(source, {})
        summary_ws.append([
            run_stamp,
            source,
            raw_count,
            kept_counts.get(source, 0),
            source_stats.get("new", 0),
            source_stats.get("total_in_sheet", 0),
        ])

    # Put the most useful sheets first.
    order = [config.TOP_MATCHES_SHEET, config.ALL_JOBS_SHEET, config.SUMMARY_SHEET]
    order += [name for name in wb.sheetnames if name not in order]
    wb._sheets = [wb[name] for name in order]  # noqa: SLF001 (openpyxl has no public reorder API)

    out_file.parent.mkdir(parents=True, exist_ok=True)
    saved_path = out_file
    try:
        wb.save(out_file)
    except PermissionError as exc:
        # WPS/Excel locks the workbook while it is open. Preserve this run's
        # fetched data in a recoverable file so a scheduled run never loses
        # results just because the interactive workbook is open. The next run
        # can merge this pending file after the lock is released.
        stamp = now_ist().strftime("%Y%m%d_%H%M%S")
        saved_path = out_file.with_name(f"{out_file.stem}.pending_{stamp}{out_file.suffix}")
        wb.save(saved_path)
        print(
            f"[excel_writer] {out_file.name} is locked ({exc}); "
            f"saved this run to {saved_path.name}."
        )
    return stats, saved_path
