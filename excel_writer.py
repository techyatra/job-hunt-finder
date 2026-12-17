"""
Writes/merges this run's results into the single persistent Excel file
(config.OUTPUT_FILE). On first run it creates the file; on every later run
it loads the existing one and merges:
  - a job already in the sheet keeps its Date Added and Applied? /
    Not Interested? values, and its other fields (Posted Date, Apply Link,
    Match %, ...) are refreshed from this run if the job was found again
  - a job not seen before is appended with Date Added = today
  - every job found this run gets Last Seen = today
  - a job not re-found today, but not yet Applied and not too old, is kept
    as-is (so the tracker accumulates history instead of losing it)
  - un-applied jobs not seen for config.MAX_TRACKED_AGE_DAYS are dropped

No duplicates: two rows are the same job if their company + title match
after normalizing ("Infosys Ltd" = "Infosys Limited", "Sr." = "Senior",
"Java Developer (Remote)" = "Java Developer") OR their apply links match
after removing tracking parameters — see dedup.py. Duplicates already in an
older file are merged on the next run, keeping any Applied?/Not Interested?
mark either copy had and the earliest Date Added. All_Jobs and Top_Matches
hold each job once even when several portals list it; the Source column
then names every portal it was found on.

Nothing the user did is lost:
  - a source that failed, was turned off, or wasn't reached this run keeps
    its sheet as it was
  - Applied?/Not Interested? typed into ANY sheet (a source sheet, All_Jobs
    or Top_Matches) is carried to every copy of that job
  - columns the user added themselves are kept
  - the previous file is copied to output/backups/ before it's replaced,
    and the new file is written to a temp file first, so a crash mid-save
    can't corrupt it
  - if the file is open in Excel and can't be replaced, the results are
    saved next to it as Job_Matches.pending-<time>.xlsx and merged back in
    automatically on the next run
Run_Summary is append-only: every run adds a new block of rows rather than
replacing the sheet.
"""

from __future__ import annotations

import os
import re
import shutil
import tempfile
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font
from openpyxl.worksheet.worksheet import Worksheet

import config
from dedup import DedupIndex, fingerprint, parse_sheet_date, row_identity_keys, shared_links
from job_utils import IST, now_ist

_LINK_COL_NAME = "Apply Link"
_MATCH_COL_NAME = "Match %"
_DATE_ADDED_COL_NAME = "Date Added"
_LAST_SEEN_COL_NAME = "Last Seen"
_APPLIED_COL_NAME = "Applied?"
_NOT_INTERESTED_COL_NAME = "Not Interested?"
_SOURCE_COL_NAME = "Source"
_MARK_COLUMNS = (_APPLIED_COL_NAME, _NOT_INTERESTED_COL_NAME)
_FRESH = "_fresh"  # internal flag on rows found in this run; never written

# Headers used by older versions of this tool -> their current name.
_LEGACY_HEADERS = {"Skills Match": "Skills Matched"}

_YES_VALUES = {"y", "yes", "applied", "done", "true", "x", "1", "✓", "✔", "✅"}
_DATE_FMT = "%d-%m-%Y"

_DERIVED_SHEETS = (config.ALL_JOBS_SHEET, config.TOP_MATCHES_SHEET)

# Filled in by write_results() for run.py to log.
last_run_info: dict = {}


# --- small helpers -----------------------------------------------------------

def _is_yes(value) -> bool:
    if value is True:
        return True
    if value is None or value is False:
        return False
    return str(value).strip().lower() in _YES_VALUES


def _is_applied(record: dict) -> bool:
    return _is_yes(record.get(_APPLIED_COL_NAME))


def _is_not_interested(record: dict) -> bool:
    return _is_yes(record.get(_NOT_INTERESTED_COL_NAME))


def _blank(value) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _date_text(value) -> str:
    """Normalize a Date Added / Last Seen cell back to dd-mm-YYYY text
    (Excel turns these into real dates when the user edits the file)."""
    parsed = parse_sheet_date(value)
    if parsed is None:
        return "" if _blank(value) else str(value)
    return parsed.strftime(_DATE_FMT)


def _parse_date(value) -> Optional[datetime]:
    parsed = parse_sheet_date(value)
    if parsed is None:
        return None
    return parsed.replace(tzinfo=IST) if parsed.tzinfo is None else parsed.astimezone(IST)


def _match_value(record: dict) -> float:
    value = record.get(_MATCH_COL_NAME)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    try:
        return float(str(value).strip().rstrip("%"))
    except (TypeError, ValueError):
        return 0.0


def _split_sources(value) -> list[str]:
    return [s.strip() for s in str(value or "").split(",") if s.strip()]


def _safe_sheet_title(name: str) -> str:
    return re.sub(r"[\[\]:*?/\\]", "_", str(name))[:31] or "Sheet"


# --- merging two copies of the same job --------------------------------------

def _pick_mark(a, b):
    """A "yes" in either copy wins; otherwise keep whatever the user typed."""
    for value in (a, b):
        if _is_yes(value):
            return value
    for value in (a, b):
        if not _blank(value):
            return value
    return ""


def merge_rows(a: dict, b: dict) -> dict:
    """
    Combine two rows that are the same job. Scraped fields come from the
    fresher copy (found in this run, else seen most recently, else higher
    Match %); the user's marks, notes and extra columns are kept from
    whichever copy has them; Date Added is the earliest; Source lists every
    portal either copy came from.
    """

    def freshness(row: dict):
        seen = _parse_date(row.get(_LAST_SEEN_COL_NAME)) or _parse_date(row.get(_DATE_ADDED_COL_NAME))
        return (bool(row.get(_FRESH)), seen or datetime.min.replace(tzinfo=IST), _match_value(row))

    base, other = (b, a) if freshness(b) >= freshness(a) else (a, b)
    merged = dict(base)

    for key, value in other.items():
        if key not in merged or _blank(merged.get(key)):
            merged[key] = value

    added = [d for d in (_parse_date(a.get(_DATE_ADDED_COL_NAME)), _parse_date(b.get(_DATE_ADDED_COL_NAME))) if d]
    if added:
        merged[_DATE_ADDED_COL_NAME] = min(added).strftime(_DATE_FMT)
    seen = [d for d in (_parse_date(a.get(_LAST_SEEN_COL_NAME)), _parse_date(b.get(_LAST_SEEN_COL_NAME))) if d]
    if seen:
        merged[_LAST_SEEN_COL_NAME] = max(seen).strftime(_DATE_FMT)

    for col in _MARK_COLUMNS:
        merged[col] = _pick_mark(a.get(col), b.get(col))

    sources = list(dict.fromkeys(_split_sources(a.get(_SOURCE_COL_NAME)) + _split_sources(b.get(_SOURCE_COL_NAME))))
    if sources:
        merged[_SOURCE_COL_NAME] = ", ".join(sources)
    merged[_FRESH] = bool(a.get(_FRESH) or b.get(_FRESH))
    return merged


# Links shared by different jobs in this run's data (set by write_results).
_skip_urls: frozenset = frozenset()


def _new_index() -> DedupIndex:
    return DedupIndex(lambda row: row_identity_keys(row, _skip_urls), merge_rows)


def _row_fp_and_link(row: dict) -> tuple[str, str]:
    return (
        fingerprint(str(row.get("Company") or ""), str(row.get("Job Title") or ""), str(row.get("Location") or "")),
        str(row.get(_LINK_COL_NAME) or ""),
    )


# --- reading -----------------------------------------------------------------

def _read_rows(ws: Worksheet) -> tuple[list[dict], list[str]]:
    """Rows of a job sheet as dicts keyed by header, plus any headers the
    user added that aren't standard columns."""
    if ws.max_row < 1:
        return [], []
    headers = []
    for cell in ws[1]:
        name = str(cell.value).strip() if cell.value is not None else ""
        headers.append(_LEGACY_HEADERS.get(name, name))
    extra = [h for h in headers if h and h not in config.SHEET_COLUMNS]
    rows: list[dict] = []
    for raw_row in ws.iter_rows(min_row=2, values_only=True):
        if not raw_row or not any(v not in (None, "") for v in raw_row):
            continue
        record = {h: v for h, v in zip(headers, raw_row) if h}
        if _blank(record.get("Job Title")) and _blank(record.get("Company")):
            continue
        for col in (_DATE_ADDED_COL_NAME, _LAST_SEEN_COL_NAME, _APPLIED_COL_NAME, _NOT_INTERESTED_COL_NAME):
            record.setdefault(col, "")
        if _blank(record[_LAST_SEEN_COL_NAME]):
            record[_LAST_SEEN_COL_NAME] = record.get(_DATE_ADDED_COL_NAME) or ""
        rows.append(record)
    return rows, extra


def _pending_files(output_path: Path) -> list[Path]:
    pattern = f"{output_path.stem}.pending-*{output_path.suffix}"
    return sorted(output_path.parent.glob(pattern), key=lambda p: p.stat().st_mtime)


def _wait_for_unlock(action, what: str):
    """Run action(); if Excel has the file locked, ask the user to close it
    and try again a few times before giving up."""
    attempts = max(1, config.FILE_LOCK_RETRIES)
    for attempt in range(1, attempts + 1):
        try:
            return action()
        except PermissionError:
            if attempt == attempts:
                raise
            print(
                f"[excel_writer] {what} is open in another program (probably Excel). "
                f"Close it — retrying in {config.FILE_LOCK_RETRY_SECONDS}s "
                f"(attempt {attempt}/{attempts - 1})..."
            )
            time.sleep(config.FILE_LOCK_RETRY_SECONDS)
    return None


def _load_existing_workbooks(output_path: Path, warnings: list[str]) -> list:
    books = []
    if output_path.exists():
        try:
            books.append(_wait_for_unlock(lambda: load_workbook(output_path), output_path.name))
        except PermissionError:
            warnings.append(
                f"{output_path.name} is locked by another program, so this run's results will be saved "
                "to a separate .pending file and merged back in on your next run. Close Excel before then."
            )
        except Exception as exc:  # noqa: BLE001 — any parse error means the file is unreadable
            backup = _backup_path(output_path, "unreadable")
            shutil.move(str(output_path), backup)
            warnings.append(
                f"{output_path.name} couldn't be read ({exc}). It was moved to {backup} (nothing deleted) "
                "and a new file was started."
            )
    for pending in _pending_files(output_path):
        try:
            books.append(load_workbook(pending))
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"Skipped unreadable {pending.name} ({exc}).")
    return books


# --- writing -----------------------------------------------------------------

def _write_sheet(ws: Worksheet, rows: list[dict], columns: list[str]) -> None:
    ws.append(columns)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    link_col = columns.index(_LINK_COL_NAME) + 1

    for row in sorted(rows, key=_match_value, reverse=True):
        values = []
        for col in columns:
            value = row.get(col, "")
            if col in (_DATE_ADDED_COL_NAME, _LAST_SEEN_COL_NAME):
                value = _date_text(value)
            values.append("" if value is None else value)
        ws.append(values)
        r = ws.max_row
        for idx, value in enumerate(values, start=1):
            # Scraped text starting with "=" would otherwise be saved as an
            # Excel formula (a job title is never a formula).
            if isinstance(value, str) and value.startswith("="):
                ws.cell(r, idx).data_type = "s"
        link = str(row.get(_LINK_COL_NAME) or "")
        if link.lower().startswith(("http://", "https://")):
            cell = ws.cell(r, link_col)
            cell.hyperlink = link
            cell.style = "Hyperlink"

    widths = [38, 24, 20, 16, 16, 14, 14, 45, 35, 10, 14, 10, 14, 30, 30]
    for idx in range(1, len(columns) + 1):
        width = widths[idx - 1] if idx <= len(widths) else 20
        ws.column_dimensions[ws.cell(1, idx).column_letter].width = width


def _backup_path(output_path: Path, label: str = "") -> Path:
    backup_dir = output_path.parent / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = now_ist().strftime("%Y-%m-%d_%H%M%S_%f")
    suffix = f"-{label}" if label else ""
    return backup_dir / f"{output_path.stem}-{stamp}{suffix}{output_path.suffix}"


def _prune_backups(output_path: Path) -> None:
    """Keep the newest config.BACKUPS_TO_KEEP routine backups. Copies of an
    unreadable file are never deleted automatically."""
    backup_dir = output_path.parent / "backups"
    if not backup_dir.exists():
        return
    keep = max(0, config.BACKUPS_TO_KEEP)
    regular = sorted(
        (p for p in backup_dir.glob(f"{output_path.stem}-*{output_path.suffix}") if "-unreadable" not in p.name),
        key=lambda p: (p.stat().st_mtime, p.name),
    )
    for old in regular[: max(0, len(regular) - keep)]:
        old.unlink(missing_ok=True)


def _save_workbook(wb: Workbook, output_path: Path, warnings: list[str]) -> Path:
    """Write to a temp file, back up the current file, then swap the new one
    in. Returns where the results actually ended up."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{output_path.stem}-", suffix=output_path.suffix, dir=output_path.parent)
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        wb.save(tmp_path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise

    pending_before = _pending_files(output_path)
    try:
        if output_path.exists():
            _wait_for_unlock(lambda: shutil.copy2(output_path, _backup_path(output_path)), output_path.name)
        _wait_for_unlock(lambda: os.replace(tmp_path, output_path), output_path.name)
    except PermissionError:
        pending = output_path.with_name(
            f"{output_path.stem}.pending-{now_ist().strftime('%Y-%m-%d_%H%M%S')}{output_path.suffix}"
        )
        os.replace(tmp_path, pending)
        warnings.append(
            f"Couldn't replace {output_path.name} (it's open in another program). This run's results are "
            f"in {pending.name}; they'll be merged into {output_path.name} automatically next run."
        )
        return pending

    # The pending files' rows are now in the main file — move them out of the way.
    for pending in pending_before:
        try:
            shutil.move(str(pending), _backup_path(output_path, "merged-pending"))
        except OSError:
            pass
    _prune_backups(output_path)
    return output_path


# --- main entry point --------------------------------------------------------

def _is_stale(record: dict) -> bool:
    if record.get(_FRESH) or _is_applied(record):
        return False
    seen = _parse_date(record.get(_LAST_SEEN_COL_NAME)) or _parse_date(record.get(_DATE_ADDED_COL_NAME))
    if seen is None:
        return False
    return (now_ist() - seen).days > config.MAX_TRACKED_AGE_DAYS


def write_results(
    results_by_source: dict[str, list[dict]],
    raw_counts: dict[str, int],
    output_path: str,
    source_status: Optional[dict[str, str]] = None,
) -> dict[str, dict[str, int]]:
    """
    results_by_source: {source_name: [row_dict, ...]} — this run's fresh,
    filtered rows (as produced by job_utils.job_to_row), WITHOUT
    Date Added/Applied? set — the merge fills those in.
    source_status: optional {source: "ok"/"empty"/"failed"/...} for Run_Summary.
    Returns {source: {"new", "total_in_sheet", "duplicates_merged"}}.
    Details for logging (warnings, where the file was saved, totals) are
    left in excel_writer.last_run_info.
    """
    out_file = Path(output_path)
    warnings: list[str] = []
    books = _load_existing_workbooks(out_file, warnings)
    today = now_ist().strftime(_DATE_FMT)

    existing_by_source: dict[str, list[dict]] = {}
    derived_rows: list[dict] = []
    extra_columns: list[str] = []
    summary_rows: list[tuple] = []
    for wb_old in books:
        for name in wb_old.sheetnames:
            ws = wb_old[name]
            if name == config.SUMMARY_SHEET:
                for old_row in ws.iter_rows(min_row=2, values_only=True):
                    if old_row and any(v not in (None, "") for v in old_row):
                        row_t = tuple(old_row)
                        if row_t not in summary_rows:
                            summary_rows.append(row_t)
                continue
            rows, extra = _read_rows(ws)
            extra_columns += [c for c in extra if c not in extra_columns]
            if name in _DERIVED_SHEETS:
                derived_rows.extend(rows)
            else:
                existing_by_source.setdefault(name, []).extend(rows)

    columns = list(config.SHEET_COLUMNS) + extra_columns

    # A link shared by different jobs found at the same time (this run, or
    # the same Date Added in the file) is a scraper's fallback/search-page
    # link, not one job's page. The same link on a later day with an edited
    # title is a repost, and does count as the same job.
    global _skip_urls
    skip: set[str] = set(shared_links(_row_fp_and_link(r) for rows in results_by_source.values() for r in rows))
    by_day: dict[str, list[dict]] = {}
    for r in [r for rows in existing_by_source.values() for r in rows] + derived_rows:
        by_day.setdefault(_date_text(r.get(_DATE_ADDED_COL_NAME)), []).append(r)
    for rows in by_day.values():
        skip |= shared_links(_row_fp_and_link(r) for r in rows)
    _skip_urls = frozenset(skip)

    # User marks from every sheet, so a "Y" typed in All_Jobs/Top_Matches
    # reaches the source sheets too (and survives the rewrite).
    marks = _new_index()
    for rows in list(existing_by_source.values()) + [derived_rows]:
        for row in rows:
            marks.add(dict(row))

    def apply_marks(row: dict) -> dict:
        rid = marks.find(row)
        if rid is None:
            return row
        known = marks.get(rid)
        row = dict(row)
        for col in _MARK_COLUMNS:
            row[col] = _pick_mark(row.get(col), known.get(col))
        added = [d for d in (_parse_date(row.get(_DATE_ADDED_COL_NAME)), _parse_date(known.get(_DATE_ADDED_COL_NAME))) if d]
        if added:
            row[_DATE_ADDED_COL_NAME] = min(added).strftime(_DATE_FMT)
        return row

    wb = Workbook()
    wb.remove(wb.active)
    stats: dict[str, dict[str, int]] = {}
    all_index = _new_index()

    sources = list(results_by_source.keys()) + [s for s in existing_by_source if s not in results_by_source]
    for source in sources:
        existing_rows = existing_by_source.get(source, [])
        index = _new_index()
        for row in existing_rows:
            index.add(row)
        duplicates_merged = index.merged_count
        existing_ids = set(index.ids())

        new_count = 0
        for fresh in results_by_source.get(source, []):
            row = dict(fresh)
            row[_FRESH] = True
            row[_DATE_ADDED_COL_NAME] = today
            row[_LAST_SEEN_COL_NAME] = today
            row.setdefault(_APPLIED_COL_NAME, "")
            row.setdefault(_NOT_INTERESTED_COL_NAME, "")
            rid = index.add(row)
            if rid not in existing_ids:
                existing_ids.add(rid)
                new_count += 1

        merged_rows = [r for r in (apply_marks(x) for x in index.values()) if not _is_stale(r)]
        ws = wb.create_sheet(_safe_sheet_title(source))
        _write_sheet(ws, merged_rows, columns)
        stats[source] = {
            "new": new_count,
            "total_in_sheet": len(merged_rows),
            "duplicates_merged": duplicates_merged,
        }
        for row in merged_rows:
            all_index.add(row)

    # Rows only left in All_Jobs (e.g. the user deleted a source sheet) stay,
    # under the same age rule.
    for row in derived_rows:
        row = apply_marks(row)
        if all_index.find(row) is None and not _is_stale(row):
            all_index.add(row)

    all_rows = all_index.values()
    all_ws = wb.create_sheet(config.ALL_JOBS_SHEET)
    _write_sheet(all_ws, all_rows, columns)

    top_rows = [
        r for r in all_rows
        if _match_value(r) >= config.TOP_MATCHES_MIN_SCORE and not _is_not_interested(r)
    ]
    top_rows = sorted(top_rows, key=_match_value, reverse=True)[: config.TOP_MATCHES_SIZE]
    top_ws = wb.create_sheet(config.TOP_MATCHES_SHEET)
    _write_sheet(top_ws, top_rows, columns)

    summary_ws = wb.create_sheet(config.SUMMARY_SHEET)
    summary_ws.append(config.SUMMARY_COLUMNS)
    for cell in summary_ws[1]:
        cell.font = Font(bold=True)
    for old_row in summary_rows:
        summary_ws.append(list(old_row))
    run_stamp = now_ist().strftime("%d-%m-%Y %H:%M")
    status = source_status or {}
    for source in list(dict.fromkeys(list(raw_counts) + list(status))):
        source_stats = stats.get(source, {})
        summary_ws.append([
            run_stamp,
            source,
            raw_counts.get(source, 0),
            source_stats.get("new", 0),
            source_stats.get("total_in_sheet", 0),
            status.get(source, "ok" if raw_counts.get(source) else "empty"),
        ])

    # Put the most useful sheets first.
    order = [config.TOP_MATCHES_SHEET, config.ALL_JOBS_SHEET, config.SUMMARY_SHEET]
    order += [name for name in wb.sheetnames if name not in order]
    wb._sheets = [wb[name] for name in order]  # noqa: SLF001 (openpyxl has no public reorder API)

    saved_to = _save_workbook(wb, out_file, warnings)
    for message in warnings:
        print(f"[excel_writer] WARNING: {message}")

    last_run_info.clear()
    last_run_info.update({
        "saved_to": saved_to,
        "warnings": warnings,
        "jobs_in_all_jobs": len(all_rows),
        "duplicates_merged": sum(s["duplicates_merged"] for s in stats.values()),
    })
    return stats
