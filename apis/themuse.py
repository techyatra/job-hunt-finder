"""The Muse public jobs API — https://www.themuse.com/developers/api/v2"""

from __future__ import annotations

from datetime import datetime
from urllib.parse import urlencode

import requests

from job_utils import JobRecord, contains_any, retry, role_matches, safe_str
from profile import Profile

THEMUSE_BASE_URL = "https://www.themuse.com/api/public/jobs"
MAX_PAGES = 3


def _matches_role(item: dict, profile: Profile) -> bool:
    blob = f"{item.get('name', '')} {item.get('contents', '')}"
    return role_matches(blob, profile) or contains_any(blob, profile.skills)


def _parse_muse_item(item: dict) -> JobRecord | None:
    title = safe_str(item.get("name"))
    if not title:
        return None

    posted = None
    pub = safe_str(item.get("publication_date"))
    if pub:
        try:
            posted = datetime.fromisoformat(pub.replace("Z", "+00:00"))
        except ValueError:
            posted = None

    levels = ", ".join(safe_str(l.get("name")) for l in (item.get("levels") or []) if l.get("name"))

    return JobRecord(
        title=title,
        company=safe_str((item.get("company") or {}).get("name")) or "Unknown",
        location="Remote",
        apply_link=safe_str((item.get("refs") or {}).get("landing_page")),
        description=safe_str(item.get("contents")),
        posted_date=posted,
        source="Remote_Jobs",
        notes=f"Level: {levels}" if levels else "",
    )


def _fetch_page(params: dict) -> list[dict]:
    url = f"{THEMUSE_BASE_URL}?{urlencode(params)}"
    resp = requests.get(url, timeout=30)
    resp.raise_for_status()
    return resp.json().get("results") or []


@retry()
def fetch_themuse_jobs(profile: Profile) -> list[JobRecord]:
    jobs: list[JobRecord] = []
    seen = set()

    for page in range(MAX_PAGES):
        try:
            results = _fetch_page({"category": "Software Engineer", "page": page})
        except Exception as exc:  # noqa: BLE001
            print(f"[The Muse] error page={page}: {exc}")
            break
        if not results:
            break
        for item in results:
            if not _matches_role(item, profile):
                continue
            job = _parse_muse_item(item)
            if not job or not job.apply_link:
                continue
            key = job.apply_link
            if key in seen:
                continue
            seen.add(key)
            jobs.append(job)
        if len(jobs) >= 15:
            break

    print(f"[The Muse] fetched {len(jobs)} matching jobs")
    return jobs
