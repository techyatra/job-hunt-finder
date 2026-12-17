"""End-to-end tests of the Excel merge: run write_results() the way run.py
does, then open the file and check what a user would see."""

from __future__ import annotations

import os
from datetime import timedelta

from openpyxl import Workbook, load_workbook

import config
import excel_writer
from job_utils import now_ist
from tests.conftest import make_row


def sheet_rows(path, sheet):
    ws = load_workbook(path)[sheet]
    headers = [c.value for c in ws[1]]
    return [dict(zip(headers, r)) for r in ws.iter_rows(min_row=2, values_only=True) if any(r)]


def run(out_file, rows_by_source, raw=None, status=None):
    raw = raw or {s: len(r) for s, r in rows_by_source.items()}
    return excel_writer.write_results(rows_by_source, raw, str(out_file), status)


def test_rerun_with_same_jobs_adds_no_duplicates(out_file):
    rows = [make_row("Java Developer", "Acme", "https://acme.com/jobs/1")]
    first = run(out_file, {"LinkedIn": rows})
    second = run(out_file, {"LinkedIn": [make_row("Java Developer", "Acme", "https://acme.com/jobs/1?utm_source=li")]})
    assert first["LinkedIn"]["new"] == 1
    assert second["LinkedIn"]["new"] == 0
    assert len(sheet_rows(out_file, "LinkedIn")) == 1
    assert len(sheet_rows(out_file, "All_Jobs")) == 1


def test_same_job_on_two_portals_is_one_row_in_all_jobs(out_file):
    run(out_file, {
        "LinkedIn": [make_row("Sr. Java Developer", "Acme Pvt Ltd", "https://linkedin.com/jobs/view/123456789", match=70)],
        "Naukri": [make_row("Senior Java Developer - Urgent", "ACME Private Limited", "https://naukri.com/j/9", source="Naukri", match=55)],
    })
    all_jobs = sheet_rows(out_file, "All_Jobs")
    top = sheet_rows(out_file, "Top_Matches")
    assert len(all_jobs) == 1 and len(top) == 1
    assert all_jobs[0]["Source"] == "LinkedIn, Naukri"
    assert all_jobs[0]["Match %"] == 70
    # per-portal sheets still show the job under each portal
    assert len(sheet_rows(out_file, "LinkedIn")) == 1
    assert len(sheet_rows(out_file, "Naukri")) == 1


def test_repost_with_changed_title_but_same_link_is_not_duplicated(out_file):
    run(out_file, {"Shine": [make_row("Java Developer", "Acme", "https://shine.com/jobs/77", source="Shine")]})
    run(out_file, {"Shine": [make_row("Java Developer - Spring Boot", "Acme", "https://shine.com/jobs/77", source="Shine")]})
    rows = sheet_rows(out_file, "Shine")
    assert len(rows) == 1
    assert rows[0]["Job Title"] == "Java Developer - Spring Boot"


def test_unknown_company_jobs_in_different_cities_are_kept_apart(out_file):
    run(out_file, {"Shine": [
        make_row("Java Developer", "Unknown", "https://shine.com/jobs/1", source="Shine", location="Noida"),
        make_row("Java Developer", "Unknown", "https://shine.com/jobs/2", source="Shine", location="Pune"),
    ]})
    assert len(sheet_rows(out_file, "Shine")) == 2


def _old_format_file(path, rows, sheet="LinkedIn", headers=None):
    """A file as an older version of the tool (or a hand edit) left it."""
    headers = headers or ["Job Title", "Company", "Location", "Salary (if shown)", "Posted Date", "Date Added",
                          "Apply Link", "Skills Match", "Match %", "Source", "Applied?", "Notes"]
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.title = sheet
    ws.append(headers)
    for r in rows:
        ws.append([r.get(h, "") for h in headers])
    wb.save(path)


def test_existing_duplicates_are_cleaned_and_marks_kept(out_file):
    today = now_ist()
    _old_format_file(out_file, [
        {"Job Title": "Java Developer", "Company": "Acme Ltd", "Date Added": (today - timedelta(days=5)).strftime("%d-%m-%Y"),
         "Apply Link": "https://acme.com/j/1", "Skills Match": "Java, Spring", "Match %": 60, "Source": "LinkedIn"},
        {"Job Title": "Java  Developer", "Company": "Acme Limited", "Date Added": (today - timedelta(days=2)).strftime("%d-%m-%Y"),
         "Apply Link": "https://acme.com/j/1?utm_campaign=z", "Match %": 62, "Source": "LinkedIn", "Applied?": "Y"},
        {"Job Title": "Python Developer", "Company": "Beta", "Date Added": today.strftime("%d-%m-%Y"), "Source": "LinkedIn"},
    ])
    stats = run(out_file, {"LinkedIn": []})
    rows = sheet_rows(out_file, "LinkedIn")
    assert len(rows) == 2
    java = next(r for r in rows if "Java" in r["Job Title"])
    assert java["Applied?"] == "Y"
    assert java["Date Added"] == (today - timedelta(days=5)).strftime("%d-%m-%Y")
    assert java["Skills Matched"] == "Java, Spring"  # old "Skills Match" column carried over
    assert stats["LinkedIn"]["duplicates_merged"] == 1
    assert excel_writer.last_run_info["duplicates_merged"] == 1


def test_mark_typed_in_all_jobs_reaches_source_sheets_and_survives(out_file):
    run(out_file, {"Naukri": [make_row("Java Developer", "Acme", "https://naukri.com/j/1", source="Naukri")]})
    wb = load_workbook(out_file)
    ws = wb["All_Jobs"]
    headers = [c.value for c in ws[1]]
    ws.cell(2, headers.index("Applied?") + 1).value = "yes"
    ws.cell(2, headers.index("Not Interested?") + 1).value = "Y"
    wb.save(out_file)

    run(out_file, {"Naukri": [make_row("Java Developer", "Acme", "https://naukri.com/j/1", source="Naukri")]})
    assert sheet_rows(out_file, "Naukri")[0]["Applied?"] == "yes"
    assert sheet_rows(out_file, "All_Jobs")[0]["Applied?"] == "yes"
    assert sheet_rows(out_file, "Top_Matches") == []  # Not Interested hides it there


def test_source_missing_from_this_run_keeps_its_sheet(out_file):
    run(out_file, {
        "LinkedIn": [make_row("Java Developer", "Acme", "https://linkedin.com/jobs/view/111111111")],
        "Naukri": [make_row("Backend Developer", "Beta", "https://naukri.com/j/2", source="Naukri", Applied="")],
    })
    wb = load_workbook(out_file)
    ws = wb["LinkedIn"]
    headers = [c.value for c in ws[1]]
    ws.cell(2, headers.index("Applied?") + 1).value = "Y"
    wb.save(out_file)

    # LinkedIn crashed / was rate-limited this time: only Naukri ran.
    run(out_file, {"Naukri": []}, raw={"Naukri": 0}, status={"Naukri": "empty", "LinkedIn": "failed"})
    linkedin = sheet_rows(out_file, "LinkedIn")
    assert len(linkedin) == 1 and linkedin[0]["Applied?"] == "Y"
    assert len(sheet_rows(out_file, "All_Jobs")) == 2
    summary = sheet_rows(out_file, "Run_Summary")
    assert {r["Source"]: r["Status"] for r in summary[-2:]} == {"Naukri": "empty", "LinkedIn": "failed"}


def test_user_added_columns_are_kept(out_file):
    run(out_file, {"LinkedIn": [make_row("Java Developer", "Acme", "https://acme.com/j/1")]})
    wb = load_workbook(out_file)
    ws = wb["LinkedIn"]
    ws.cell(1, ws.max_column + 1).value = "Interview Date"
    ws.cell(2, ws.max_column).value = "20-12-2026"
    wb.save(out_file)
    run(out_file, {"LinkedIn": [make_row("Java Developer", "Acme", "https://acme.com/j/1")]})
    assert sheet_rows(out_file, "LinkedIn")[0]["Interview Date"] == "20-12-2026"
    assert sheet_rows(out_file, "All_Jobs")[0]["Interview Date"] == "20-12-2026"


def test_excel_converted_dates_and_expiry_by_last_seen(out_file):
    old = (now_ist() - timedelta(days=config.MAX_TRACKED_AGE_DAYS + 5)).replace(tzinfo=None)
    recent = (now_ist() - timedelta(days=3)).replace(tzinfo=None)
    headers = list(config.SHEET_COLUMNS)
    _old_format_file(out_file, [
        # Excel turned these text dates into real dates when the user saved
        {"Job Title": "Expired Job", "Company": "A", "Date Added": old, "Last Seen": old, "Source": "LinkedIn"},
        {"Job Title": "Old But Applied", "Company": "B", "Date Added": old, "Last Seen": old, "Applied?": True, "Source": "LinkedIn"},
        {"Job Title": "Added Long Ago Seen Lately", "Company": "C", "Date Added": old, "Last Seen": recent, "Source": "LinkedIn"},
    ], headers=headers)
    run(out_file, {"LinkedIn": []})
    titles = {r["Job Title"]: r for r in sheet_rows(out_file, "LinkedIn")}
    assert set(titles) == {"Old But Applied", "Added Long Ago Seen Lately"}
    assert titles["Old But Applied"]["Date Added"] == old.strftime("%d-%m-%Y")  # written back as text


def test_formula_like_text_is_saved_as_text(out_file):
    run(out_file, {"LinkedIn": [make_row('=HYPERLINK("http://evil","Click")', "Acme", "https://acme.com/j/1")]})
    cell = load_workbook(out_file)["LinkedIn"].cell(2, 1)
    assert cell.data_type == "s"


def test_unreadable_file_is_moved_to_backups_not_deleted(out_file):
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_bytes(b"this is not a spreadsheet")
    run(out_file, {"LinkedIn": [make_row("Java Developer", "Acme", "https://acme.com/j/1")]})
    backups = list((out_file.parent / "backups").glob("*-unreadable.xlsx"))
    assert len(backups) == 1 and backups[0].read_bytes() == b"this is not a spreadsheet"
    assert len(sheet_rows(out_file, "LinkedIn")) == 1
    assert any("couldn't be read" in w for w in excel_writer.last_run_info["warnings"])


def test_locked_file_saves_pending_and_next_run_merges_it(out_file, monkeypatch):
    run(out_file, {"LinkedIn": [make_row("Java Developer", "Acme", "https://acme.com/j/1")]})

    real_replace = os.replace

    def locked_replace(src, dst):
        if str(dst) == str(out_file):
            raise PermissionError("file is open in Excel")
        return real_replace(src, dst)

    monkeypatch.setattr(excel_writer.os, "replace", locked_replace)
    run(out_file, {"LinkedIn": [make_row("Python Developer", "Beta", "https://beta.com/j/2")]})
    pending = list(out_file.parent.glob("Job_Matches.pending-*.xlsx"))
    assert len(pending) == 1
    assert excel_writer.last_run_info["saved_to"] == pending[0]
    assert len(sheet_rows(out_file, "LinkedIn")) == 1  # main file untouched

    monkeypatch.setattr(excel_writer.os, "replace", real_replace)
    run(out_file, {"LinkedIn": []})
    titles = {r["Job Title"] for r in sheet_rows(out_file, "LinkedIn")}
    assert titles == {"Java Developer", "Python Developer"}
    assert list(out_file.parent.glob("Job_Matches.pending-*.xlsx")) == []
    summary = [tuple(r.values()) for r in sheet_rows(out_file, "Run_Summary")]
    assert len(summary) == len(set(summary))  # the pending file's summary rows aren't repeated


def test_backups_are_made_and_pruned(out_file, monkeypatch):
    monkeypatch.setattr(config, "BACKUPS_TO_KEEP", 2)
    for i in range(5):
        run(out_file, {"LinkedIn": [make_row(f"Job {i}", "Acme", f"https://acme.com/j/{i}")]})
    backups = list((out_file.parent / "backups").glob("Job_Matches-*.xlsx"))
    assert len(backups) == 2


def test_different_jobs_sharing_one_fallback_link_stay_separate(out_file):
    shared = "https://example-portal.com/listing/42"  # e.g. a scraper's fallback link
    run(out_file, {"Hirect": [
        make_row("Java Developer", "Acme", shared, source="Hirect"),
        make_row("Python Developer", "Beta", shared, source="Hirect"),
    ]})
    assert len(sheet_rows(out_file, "Hirect")) == 2
    run(out_file, {"Hirect": [make_row("Java Developer", "Acme", shared, source="Hirect")]})
    assert len(sheet_rows(out_file, "Hirect")) == 2
