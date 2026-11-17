"""Remotive remote-jobs API — https://remotive.com/api/remote-jobs"""

from __future__ import annotations

from datetime import datetime, timedelta

import requests

import config
from job_utils import JobRecord, contains_any, now_ist, retry, role_matches, safe_str
from profile import Profile

REMOTIVE_API_URL = "https://remotive.com/api/remote-jobs?category=software-dev"


def _matches_role(job: dict, profile: Profile) -> bool:
    blob = f"{job.get('title', '')} {' '.join(job.get('tags') or [])} {job.get('description', '')[:800]}"
    return role_matches(blob, profile) or contains_any(blob, profile.skills)


def _parse_remotive_item(item: dict) -> JobRecord | None:
    title = safe_str(item.get("title"))
    if not title:
        return None

    location = "Remote"
    req_loc = safe_str(item.get("candidate_required_location"))
    if req_loc:
        location = f"Remote ({req_loc})"

    posted = None
    pub = safe_str(item.get("publication_date"))
    if pub:
        try:
            posted = datetime.fromisoformat(pub.replace("Z", "+00:00"))
        except ValueError:
            posted = None

    return JobRecord(
        title=title,
        company=safe_str(item.get("company_name")) or "Unknown",
        location=location,
        salary=safe_str(item.get("salary")),
        posted_date=posted,
        apply_link=safe_str(item.get("url")),
        description=safe_str(item.get("description")),
        source="Remote_Jobs",
        notes=f"Category: {safe_str(item.get('category'))}",
    )


@retry()
def fetch_remotive_jobs(profile: Profile) -> list[JobRecord]:
    jobs: list[JobRecord] = []
    seen = set()
    cutoff = now_ist() - timedelta(hours=config.HOURS_LOOKBACK * 4)  # remote roles churn slower

    try:
        resp = requests.get(REMOTIVE_API_URL, timeout=30)
        resp.raise_for_status()
        raw_jobs = resp.json().get("jobs") or []
    except Exception as exc:  # noqa: BLE001
        print(f"[Remotive] error: {exc}")
        return []

    for item in raw_jobs:
        if not _matches_role(item, profile):
            continue
        job = _parse_remotive_item(item)
        if not job:
            continue
        if job.posted_date:
            posted = job.posted_date
            if posted.tzinfo is None:
                posted = posted.replace(tzinfo=now_ist().tzinfo)
            if posted < cutoff:
                continue
        key = job.apply_link or f"{job.company}_{job.title}"
        if key in seen:
            continue
        seen.add(key)
        jobs.append(job)

    print(f"[Remotive] fetched {len(jobs)} matching jobs")
    return jobs
