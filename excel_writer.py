"""Writes the run's results to a fresh Excel workbook: one sheet per source,
plus All_Jobs (deduped, ranked), Top_Matches (best N) and Run_Summary."""

from __future__ import annotations

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.worksheet.worksheet import Worksheet

import config
from job_utils import JobRecord, dedup_key, format_dt


def _write_rows(ws: Worksheet, jobs: list[JobRecord]) -> None:
    ws.append(config.SHEET_COLUMNS)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for job in sorted(jobs, key=lambda j: j.match_pct, reverse=True):
        ws.append([
            job.title,
            job.company,
            job.location,
            job.salary,
            format_dt(job.posted_date),
            job.apply_link,
            job.skills_matched,
            job.match_pct,
            job.source,
            job.notes,
        ])
    widths = [38, 24, 20, 16, 16, 45, 35, 10, 14, 30]
    for idx, width in enumerate(widths, start=1):
        ws.column_dimensions[ws.cell(1, idx).column_letter].width = width


def write_results(
    results_by_source: dict[str, list[JobRecord]],
    raw_counts: dict[str, int],
    output_path: str,
) -> None:
    wb = Workbook()
    wb.remove(wb.active)

    all_jobs: list[JobRecord] = []
    seen_keys: set[str] = set()

    for source, jobs in results_by_source.items():
        if not jobs:
            continue
        sheet_name = source[:31]
        ws = wb.create_sheet(sheet_name)
        _write_rows(ws, jobs)

        for job in jobs:
            key = dedup_key(job.company, job.title)
            if key in seen_keys:
                continue
            seen_keys.add(key)
            all_jobs.append(job)

    all_ws = wb.create_sheet(config.ALL_JOBS_SHEET)
    _write_rows(all_ws, all_jobs)

    top_matches = [j for j in all_jobs if j.match_pct >= config.TOP_MATCHES_MIN_SCORE]
    top_matches = sorted(top_matches, key=lambda j: j.match_pct, reverse=True)[: config.TOP_MATCHES_SIZE]
    top_ws = wb.create_sheet(config.TOP_MATCHES_SHEET)
    _write_rows(top_ws, top_matches)

    summary_ws = wb.create_sheet(config.SUMMARY_SHEET)
    summary_ws.append(config.SUMMARY_COLUMNS)
    for cell in summary_ws[1]:
        cell.font = Font(bold=True)
    for source, raw_count in raw_counts.items():
        kept_count = len(results_by_source.get(source, []))
        summary_ws.append([source, raw_count, kept_count])

    # Put the most useful sheets first.
    order = [config.TOP_MATCHES_SHEET, config.ALL_JOBS_SHEET, config.SUMMARY_SHEET]
    order += [name for name in wb.sheetnames if name not in order]
    wb._sheets = [wb[name] for name in order]  # noqa: SLF001 (openpyxl has no public reorder API)

    wb.save(output_path)
