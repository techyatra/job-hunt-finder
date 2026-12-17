"""LinkedIn / Indeed / Glassdoor / Google Jobs via the python-jobspy package."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

import pandas as pd

import config
from job_utils import JobRecord, clean_location, format_salary, safe_str
from profile import Profile


def _row_to_job(row) -> Optional[JobRecord]:
    title = safe_str(row.get("title"))
    if not title:
        return None

    location = safe_str(row.get("location"))
    if not location:
        parts = [safe_str(row.get("city")), safe_str(row.get("state")), safe_str(row.get("country"))]
        location = ", ".join(p for p in parts if p)

    # jobspy gives NaN (not None) for a missing salary — format_salary keeps
    # that from showing up in the sheet as "nan-nan".
    salary = format_salary(row.get("min_amount"), row.get("max_amount"), safe_str(row.get("currency")))

    posted_dt = None
    posted = row.get("date_posted")
    if posted is not None and not (isinstance(posted, float) and pd.isna(posted)):
        if isinstance(posted, datetime):
            posted_dt = posted
        else:
            try:
                posted_dt = pd.to_datetime(posted).to_pydatetime()
            except Exception:  # noqa: BLE001
                posted_dt = None

    site = safe_str(row.get("site", ""))
    sheet = config.PLATFORM_SHEET_NAMES.get(f"jobspy_{site.lower()}", site.title() or "jobspy")

    return JobRecord(
        title=title,
        company=safe_str(row.get("company")) or "Unknown",
        location=clean_location(location),
        salary=salary,
        posted_date=posted_dt,
        apply_link=safe_str(row.get("job_url") or row.get("job_url_direct")),
        description=safe_str(row.get("description")),
        source=sheet,
    )


def scrape_jobspy(profile: Profile) -> dict[str, list[JobRecord]]:
    """Returns {sheet_name: [JobRecord, ...]} grouped by site."""
    try:
        from jobspy import scrape_jobs
    except ImportError:
        print("[jobspy] python-jobspy not installed — skipping LinkedIn/Indeed/Glassdoor/Google")
        return {}

    results: dict[str, list[JobRecord]] = {}
    search_term = profile.roles[0]
    # "Hybrid" is a work mode, not a place — searching LinkedIn for jobs
    # "in Hybrid" wastes a request (and a rate-limit slot) on nonsense results.
    locations = [
        loc for loc in profile.locations
        if loc.strip().lower() not in ("remote", "work from home", "wfh", "hybrid", "onsite", "on-site")
    ]
    if not locations:
        if profile.locations:
            print(
                "[jobspy] every location in your profile is 'Remote'/'Hybrid' — jobspy needs a real "
                "city/country for LinkedIn/Indeed/Glassdoor/Google, so it's skipped here. "
                "Remote roles are still covered by Remotive/The Muse."
            )
            return results
        locations = ["India"]

    for location in locations:
        print(f"[jobspy] scraping location={location}")
        try:
            df = scrape_jobs(
                site_name=config.JOBSPY_SITES,
                search_term=search_term,
                google_search_term=f"{search_term} {location}",
                location=location,
                results_wanted=config.JOBSPY_RESULTS_WANTED,
                hours_old=config.HOURS_LOOKBACK,
                country_indeed=config.JOBSPY_COUNTRY_INDEED,
                linkedin_fetch_description=True,
                verbose=1,
            )
        except Exception as exc:  # noqa: BLE001
            print(f"[jobspy] error for {location}: {exc}")
            continue

        if df is None or df.empty:
            continue

        for _, row in df.iterrows():
            job = _row_to_job(row)
            if job:
                results.setdefault(job.source, []).append(job)

    return results
