"""Instahyre scraper — public job_search API, HTML fallback. Query built from the user's profile."""

from __future__ import annotations

from urllib.parse import urlencode

from job_utils import JobRecord, contains_any, retry, safe_str
from profile import Profile
from scrapers.base import (
    _request_headers,
    card_to_job,
    debug_response,
    extract_by_patterns,
    fetch_html,
    new_session,
    polite_delay,
    soup_from_html,
    text,
)

INSTAHYRE_API = "https://www.instahyre.com/api/v1/job_search"

_JUNK = ("find jobs", "search jobs", "candidate login", "employer login", "instahyre.com/search")


def _is_real_job(title: str, link: str) -> bool:
    blob = f"{title} {link}".lower()
    if any(j in blob for j in _JUNK):
        return False
    return "/job-" in link or "/job/" in link or "/jobs/" in link


def _parse_instahyre_api_item(item: dict) -> JobRecord | None:
    title = safe_str(item.get("title"))
    employer = item.get("employer") or {}
    company = safe_str(employer.get("company_name") or employer.get("name"))
    location = safe_str(item.get("locations"))
    link = safe_str(item.get("public_url"))
    if link and not link.startswith("http"):
        link = "https://www.instahyre.com" + link
    description = safe_str(item.get("description") or item.get("skills") or item.get("job_summary"))
    return card_to_job(title, company, location, link, description, source="Instahyre")


def _scrape_instahyre_api(profile: Profile) -> list[JobRecord]:
    jobs: list[JobRecord] = []
    seen = set()
    session = new_session(referer="https://www.google.com/")
    try:
        session.get("https://www.google.com/", timeout=20)
    except Exception as exc:  # noqa: BLE001
        print(f"[DEBUG instahyre_warmup] {exc}")

    skill_terms = profile.skills[:3] or profile.roles[:1]
    for term in skill_terms:
        for offset in (0, 50):
            params = {"skills": term, "offset": offset, "limit": 50}
            url = f"{INSTAHYRE_API}?{urlencode(params)}"
            try:
                polite_delay()
                resp = session.get(
                    url,
                    headers=_request_headers(
                        session, {"Referer": "https://www.google.com/", "Accept": "application/json"},
                        json_accept=True,
                    ),
                    timeout=30,
                )
                debug_response(f"instahyre_api_{term}_{offset}", resp)
                if resp.status_code != 200:
                    continue
                for item in resp.json().get("objects") or []:
                    if not isinstance(item, dict):
                        continue
                    job = _parse_instahyre_api_item(item)
                    if not job or not _is_real_job(job.title, job.apply_link):
                        continue
                    key = job.apply_link or f"{job.company}_{job.title}"
                    if key in seen:
                        continue
                    seen.add(key)
                    jobs.append(job)
            except Exception as exc:  # noqa: BLE001
                print(f"[DEBUG instahyre_api] error: {exc}")

    return jobs


def _scrape_instahyre_html(profile: Profile) -> list[JobRecord]:
    jobs: list[JobRecord] = []
    term = (profile.skills[:1] or profile.roles[:1] or ["developer"])[0]
    url = f"https://www.instahyre.com/jobs/?skills={term.lower().replace(' ', '+')}"
    try:
        html = fetch_html(url, label="instahyre_html")
    except Exception as exc:  # noqa: BLE001
        print(f"[Instahyre] HTML fetch failed: {exc}")
        return jobs

    soup = soup_from_html(html)
    for card in soup.select(
        ".job-card, .job-listing, article, .search-result, .job-profile, [class*='JobCard'], [class*='job-card']"
    ):
        title_el = card.select_one("h2, h3, .job-title, a[href*='/job/']") or card.select_one("a")
        company_el = card.select_one(".company-name, .employer, .company")
        loc_el = card.select_one(".location, .job-location")
        link_el = card.select_one("a[href*='/job/'], a[href*='/jobs/'], a[href*='/job-']") or title_el

        link = link_el.get("href", url) if link_el else url
        if link.startswith("/"):
            link = "https://www.instahyre.com" + link

        job = card_to_job(text(title_el), text(company_el), text(loc_el), link, text(card), source="Instahyre")
        if job and _is_real_job(job.title, job.apply_link):
            jobs.append(job)

    if not jobs:
        jobs = [j for j in extract_by_patterns(html, "https://www.instahyre.com", "Instahyre") if _is_real_job(j.title, j.apply_link)]
    return jobs


@retry()
def scrape_instahyre(profile: Profile) -> list[JobRecord]:
    print("[Instahyre] Trying job_search API...")
    jobs = _scrape_instahyre_api(profile)
    if jobs:
        return jobs
    print("[Instahyre] API empty — trying HTML...")
    return _scrape_instahyre_html(profile)
