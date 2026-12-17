#!/usr/bin/env python3
"""
Job Hunt Finder — generic job search tool.

Put your resume in input/ and fill in input/search_profile.txt with the
roles and locations you want, then run:

    python run.py

It searches LinkedIn, Indeed, Naukri, Instahyre, Cutshort, Foundit, Shine,
Freshersworld, Remotive and The Muse, scores every job against your resume
and search profile, and merges the results into output/Job_Matches.xlsx —
one persistent file that accumulates across runs (new jobs get added,
nothing you've already seen or marked Applied gets overwritten).
"""

from __future__ import annotations

import sys
from datetime import datetime

import config
import excel_writer
import profile as profile_module
from job_utils import (
    JobRecord,
    RunLogger,
    compute_match_score,
    dedupe_jobs,
    job_to_row,
    now_ist,
    passes_recency,
    rejection_reason,
)
from scrapers.jobspy_source import scrape_jobspy


def _run_source(name: str, fetch_fn, logger: RunLogger) -> tuple[list[JobRecord], str]:
    """Runs fetch_fn and logs the outcome. Returns (jobs, status) where status
    is "ok", "empty" (the portal answered but gave nothing — often blocked or
    its page layout changed) or "failed" (an error). Caller is responsible for
    checking config.SOURCES_TO_RUN first — this just executes and reports."""
    try:
        logger.log(f"{name}: searching...")
        jobs = fetch_fn() or []
    except Exception as exc:  # noqa: BLE001
        logger.log(f"{name}: FAILED — {exc}")
        return [], "failed"
    logger.log(f"{name}: fetched {len(jobs)} raw jobs")
    if not jobs:
        logger.log(
            f"{name}: returned nothing — the site may be blocking automated searches or may have "
            "changed its page layout. Its sheet keeps the jobs from earlier runs."
        )
        return [], "empty"
    return jobs, "ok"


def _check_run_frequency(logger: RunLogger) -> None:
    """Warns (doesn't block) if run.py was already run recently today."""
    if not config.LAST_RUN_FILE.exists():
        return
    try:
        last_run = datetime.fromisoformat(config.LAST_RUN_FILE.read_text().strip())
    except ValueError:
        return
    hours_since = (now_ist() - last_run).total_seconds() / 3600
    if hours_since < config.MIN_HOURS_BETWEEN_RUNS:
        message = (
            f"You last ran this {hours_since:.1f} hour(s) ago. Running again this soon "
            f"is fine, but most sources only look back {config.SUBSEQUENT_RUN_LOOKBACK_HOURS}h, "
            "so you'll likely see few or no new jobs beyond what's already in your Excel file. "
            f"Recommended: run about once every {config.MIN_HOURS_BETWEEN_RUNS}+ hours."
        )
        banner = "!" * 70
        print(f"\n{banner}\nWARNING: {message}\n{banner}\n")
        logger.log(f"WARNING: {message}")


def _lookback_hours(is_first_run: bool) -> int:
    """How far back (by posted date) to keep jobs this run. Normally
    SUBSEQUENT_RUN_LOOKBACK_HOURS, but if you haven't run it for several days
    the window stretches to cover the whole gap (plus a few hours' overlap),
    up to the first-run window — otherwise jobs posted on the days you skipped
    would be filtered out as "too old" and never reach your sheet."""
    first_run_hours = config.FIRST_RUN_LOOKBACK_DAYS * 24
    if is_first_run:
        return first_run_hours
    if not config.LAST_RUN_FILE.exists():
        return first_run_hours
    try:
        last_run = datetime.fromisoformat(config.LAST_RUN_FILE.read_text().strip())
    except ValueError:
        return first_run_hours
    if last_run.tzinfo is None:
        last_run = last_run.replace(tzinfo=now_ist().tzinfo)
    hours_since = (now_ist() - last_run).total_seconds() / 3600
    gap_hours = int(hours_since) + LOOKBACK_OVERLAP_HOURS
    return max(config.SUBSEQUENT_RUN_LOOKBACK_HOURS, min(gap_hours, first_run_hours))


LOOKBACK_OVERLAP_HOURS = 6


def _record_run_time() -> None:
    config.LOGS_DIR.mkdir(parents=True, exist_ok=True)
    config.LAST_RUN_FILE.write_text(now_ist().isoformat())


def main() -> int:
    logger = RunLogger()
    logger.log("=== Job Hunt Finder run started ===")

    is_first_run = not config.OUTPUT_FILE.exists()
    lookback_hours = _lookback_hours(is_first_run)
    if is_first_run:
        logger.log(
            f"No existing {config.OUTPUT_FILE.name} found — this is the first run, "
            f"looking back {config.FIRST_RUN_LOOKBACK_DAYS} days to seed your tracker."
        )
    else:
        logger.log(f"Existing {config.OUTPUT_FILE.name} found — looking back {lookback_hours}h for new jobs.")
        _check_run_frequency(logger)

    candidate = profile_module.load_profile()

    raw_counts: dict[str, int] = {}
    results_by_source: dict[str, list[JobRecord]] = {}
    source_status: dict[str, str] = {}

    def set_status(source_label: str, status: str) -> None:
        # Remote_Jobs is fed by two APIs: "ok" from either one wins.
        if source_status.get(source_label) != "ok":
            source_status[source_label] = status

    def keep(source_label: str, jobs: list[JobRecord]) -> None:
        raw_counts[source_label] = raw_counts.get(source_label, 0) + len(jobs)
        reasons: dict[str, int] = {}
        survivors: list[JobRecord] = []
        for j in jobs:
            reason = rejection_reason(j, candidate)
            if reason is None and not passes_recency(j, lookback_hours):
                reason = "recency"
            if reason is not None:
                reasons[reason] = reasons.get(reason, 0) + 1
                continue
            j.match_pct = compute_match_score(j, candidate)
            survivors.append(j)

        # Same job twice in one source (e.g. found by two search terms, or
        # by both Remotive and The Muse) -> keep one. Matching is on
        # normalized company + title or on the apply link — see dedup.py.
        existing = results_by_source.setdefault(source_label, [])
        results_by_source[source_label] = dedupe_jobs(existing + survivors)

        reason_str = ", ".join(
            f"{name}={count}" for name, count in sorted(reasons.items(), key=lambda kv: -kv[1])
        ) or "none"
        logger.log(f"  {source_label}: kept {len(survivors)}/{len(jobs)} after filtering (rejected: {reason_str})")

    interrupted = False
    try:
        # --- Indian job portals ---
        from scrapers import (
            scrape_apna,
            scrape_cutshort,
            scrape_foundit,
            scrape_freshersworld,
            scrape_hirect,
            scrape_instahyre,
            scrape_internshala,
            scrape_naukri,
            scrape_shine,
            scrape_unstop,
            scrape_wellfound,
            scrape_workindia,
        )

        portal_map = {
            "naukri": ("Naukri", scrape_naukri),
            "instahyre": ("Instahyre", scrape_instahyre),
            "cutshort": ("Cutshort", scrape_cutshort),
            "foundit": ("Foundit", scrape_foundit),
            "shine": ("Shine", scrape_shine),
            "freshersworld": ("Freshersworld", scrape_freshersworld),
            "internshala": ("Internshala", scrape_internshala),
            "wellfound": ("Wellfound", scrape_wellfound),
            "workindia": ("WorkIndia", scrape_workindia),
            "apna": ("Apna", scrape_apna),
            "unstop": ("Unstop", scrape_unstop),
            "hirect": ("Hirect", scrape_hirect),
        }
        for key, (sheet_name, fn) in portal_map.items():
            if not config.SOURCES_TO_RUN.get(key):
                logger.log(f"{sheet_name}: skipped (disabled in config.py)")
                continue
            jobs, status = _run_source(sheet_name, lambda fn=fn: fn(candidate), logger)
            set_status(sheet_name, status)
            keep(sheet_name, jobs)

        # --- LinkedIn / Indeed / Glassdoor / Google via jobspy ---
        if config.SOURCES_TO_RUN.get("jobspy"):
            logger.log("jobspy: searching LinkedIn/Indeed/Glassdoor/Google...")
            jobspy_sheets = [
                config.PLATFORM_SHEET_NAMES.get(f"jobspy_{site}", site.title()) for site in config.JOBSPY_SITES
            ]
            try:
                jobspy_results = scrape_jobspy(candidate)
                for sheet_name in jobspy_sheets:
                    if sheet_name not in jobspy_results:
                        logger.log(
                            f"{sheet_name}: returned nothing (LinkedIn in particular blocks repeated "
                            "searches for a while — try again in a few hours)."
                        )
                        set_status(sheet_name, "empty")
                for sheet_name, jobs in jobspy_results.items():
                    set_status(sheet_name, "ok" if jobs else "empty")
                    keep(sheet_name, jobs)
            except Exception as exc:  # noqa: BLE001
                logger.log(f"jobspy: FAILED — {exc}")
                for sheet_name in jobspy_sheets:
                    set_status(sheet_name, "failed")
        else:
            logger.log("jobspy: skipped (disabled in config.py)")

        # --- Remote job APIs ---
        from apis import fetch_remotive_jobs, fetch_themuse_jobs

        if config.SOURCES_TO_RUN.get("remotive"):
            jobs, status = _run_source("Remotive", lambda: fetch_remotive_jobs(candidate), logger)
            set_status("Remote_Jobs", status)
            keep("Remote_Jobs", jobs)
        else:
            logger.log("Remotive: skipped (disabled in config.py)")

        if config.SOURCES_TO_RUN.get("themuse"):
            jobs, status = _run_source("The Muse", lambda: fetch_themuse_jobs(candidate), logger)
            set_status("Remote_Jobs", status)
            keep("Remote_Jobs", jobs)
        else:
            logger.log("The Muse: skipped (disabled in config.py)")
    except KeyboardInterrupt:
        # Ctrl+C (or closing a slow run) stops the searching, but whatever
        # was already found is still saved, and sources that weren't reached
        # keep their sheets from earlier runs.
        interrupted = True
        logger.log("Stopped by you (Ctrl+C) — saving the jobs found so far...")

    rows_by_source = {source: [job_to_row(j) for j in jobs] for source, jobs in results_by_source.items()}

    stats = excel_writer.write_results(rows_by_source, raw_counts, str(config.OUTPUT_FILE), source_status)
    info = excel_writer.last_run_info
    saved_to = info.get("saved_to", config.OUTPUT_FILE)
    for warning in info.get("warnings", []):
        logger.log(f"WARNING: {warning}")
    if info.get("duplicates_merged"):
        logger.log(f"Merged {info['duplicates_merged']} duplicate row(s) already in the file (marks kept).")
    logger.log(f"Excel updated: {saved_to}")
    logger.save()
    if not interrupted:
        _record_run_time()

    total_new = sum(s.get("new", 0) for s in stats.values())
    print("=" * 50)
    print("Job Hunt Finder — run complete" + (" (stopped early)" if interrupted else ""))
    print(f"New jobs this run: {total_new}")
    print(f"Unique jobs now tracked (All_Jobs): {info.get('jobs_in_all_jobs', 0)}")
    print(f"Excel file: {saved_to}")
    print("=" * 50)
    return 0


if __name__ == "__main__":
    sys.exit(main())
