#!/usr/bin/env python3
"""
Job Hunt Finder — generic job search tool.

Put your resume in input/ and fill in input/search_profile.txt with the
roles and locations you want, then run:

    python run.py

It searches LinkedIn, Indeed, Naukri, Instahyre, Cutshort, Foundit, Shine,
Freshersworld, Remotive and The Muse, scores every job against your resume
and search profile, and writes an Excel file to output/.
"""

from __future__ import annotations

import sys

import config
import excel_writer
import profile as profile_module
from job_utils import JobRecord, RunLogger, now_ist, passes_filters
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


def main() -> int:
    logger = RunLogger()
    logger.log("=== Job Hunt Finder run started ===")

    candidate = profile_module.load_profile()

    raw_counts: dict[str, int] = {}
    results_by_source: dict[str, list[JobRecord]] = {}

    def keep(source_label: str, jobs: list[JobRecord]) -> None:
        raw_counts[source_label] = raw_counts.get(source_label, 0) + len(jobs)
        kept = [j for j in jobs if passes_filters(j, candidate)]
        results_by_source.setdefault(source_label, []).extend(kept)
        logger.log(f"  {source_label}: kept {len(kept)}/{len(jobs)} after filtering")

    # --- Indian job portals ---
    from scrapers import (
        scrape_cutshort,
        scrape_foundit,
        scrape_freshersworld,
        scrape_instahyre,
        scrape_naukri,
        scrape_shine,
    )

    portal_map = {
        "naukri": ("Naukri", scrape_naukri),
        "instahyre": ("Instahyre", scrape_instahyre),
        "cutshort": ("Cutshort", scrape_cutshort),
        "foundit": ("Foundit", scrape_foundit),
        "shine": ("Shine", scrape_shine),
        "freshersworld": ("Freshersworld", scrape_freshersworld),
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

    config.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = now_ist().strftime("%Y-%m-%d_%H%M")
    output_path = str(config.OUTPUT_DIR / config.OUTPUT_FILENAME_PATTERN.format(timestamp=timestamp))

    excel_writer.write_results(results_by_source, raw_counts, output_path)
    logger.log(f"Excel written: {output_path}")
    logger.save()

    total_kept = sum(len(jobs) for jobs in results_by_source.values())
    print("=" * 50)
    print("Job Hunt Finder — run complete")
    print(f"Total matching jobs: {total_kept}")
    print(f"Excel file: {output_path}")
    print("=" * 50)
    return 0


if __name__ == "__main__":
    sys.exit(main())
