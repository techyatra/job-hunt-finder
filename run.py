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


def _run_source(name: str, fetch_fn, logger: RunLogger) -> list[JobRecord]:
    """Runs fetch_fn and logs the outcome. Caller is responsible for checking
    config.SOURCES_TO_RUN first — this just executes and reports."""
    try:
        logger.log(f"{name}: searching...")
        jobs = fetch_fn()
        logger.log(f"{name}: fetched {len(jobs)} raw jobs")
        return jobs
    except Exception as exc:  # noqa: BLE001
        logger.log(f"{name}: FAILED — {exc}")
        return []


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


def _record_run_time() -> None:
    config.LOGS_DIR.mkdir(parents=True, exist_ok=True)
    config.LAST_RUN_FILE.write_text(now_ist().isoformat())


def main() -> int:
    logger = RunLogger()
    logger.log("=== Job Hunt Finder run started ===")

    is_first_run = not config.OUTPUT_FILE.exists()
    lookback_hours = (
        config.FIRST_RUN_LOOKBACK_DAYS * 24 if is_first_run else config.SUBSEQUENT_RUN_LOOKBACK_HOURS
    )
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

        survivors = dedupe_jobs(survivors)
        existing = results_by_source.setdefault(source_label, [])
        existing_keys = {(j.company.lower(), j.title.lower()) for j in existing}
        for job in survivors:
            k = (job.company.lower(), job.title.lower())
            if k in existing_keys:
                continue
            existing_keys.add(k)
            existing.append(job)

        reason_str = ", ".join(
            f"{name}={count}" for name, count in sorted(reasons.items(), key=lambda kv: -kv[1])
        ) or "none"
        logger.log(f"  {source_label}: kept {len(survivors)}/{len(jobs)} after filtering (rejected: {reason_str})")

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
        jobs = _run_source(sheet_name, lambda fn=fn: fn(candidate), logger)
        keep(sheet_name, jobs)

    # --- LinkedIn / Indeed / Glassdoor / Google via jobspy ---
    if config.SOURCES_TO_RUN.get("jobspy"):
        logger.log("jobspy: searching LinkedIn/Indeed/Glassdoor/Google...")
        try:
            jobspy_results = scrape_jobspy(candidate)
            for sheet_name, jobs in jobspy_results.items():
                keep(sheet_name, jobs)
        except Exception as exc:  # noqa: BLE001
            logger.log(f"jobspy: FAILED — {exc}")
    else:
        logger.log("jobspy: skipped (disabled in config.py)")

    # --- Remote job APIs ---
    from apis import fetch_remotive_jobs, fetch_themuse_jobs

    if config.SOURCES_TO_RUN.get("remotive"):
        jobs = _run_source("Remotive", lambda: fetch_remotive_jobs(candidate), logger)
        keep("Remote_Jobs", jobs)
    else:
        logger.log("Remotive: skipped (disabled in config.py)")

    if config.SOURCES_TO_RUN.get("themuse"):
        jobs = _run_source("The Muse", lambda: fetch_themuse_jobs(candidate), logger)
        keep("Remote_Jobs", jobs)
    else:
        logger.log("The Muse: skipped (disabled in config.py)")

    rows_by_source = {source: [job_to_row(j) for j in jobs] for source, jobs in results_by_source.items()}

    stats = excel_writer.write_results(rows_by_source, raw_counts, str(config.OUTPUT_FILE))
    logger.log(f"Excel updated: {config.OUTPUT_FILE}")
    logger.save()
    _record_run_time()

    total_new = sum(s.get("new", 0) for s in stats.values())
    total_in_sheets = sum(s.get("total_in_sheet", 0) for s in stats.values())
    print("=" * 50)
    print("Job Hunt Finder — run complete")
    print(f"New/updated matches this run: {total_new}")
    print(f"Total jobs now tracked (across all sources, deduped per sheet): {total_in_sheets}")
    print(f"Excel file: {config.OUTPUT_FILE}")
    print("=" * 50)
    return 0


if __name__ == "__main__":
    sys.exit(main())
