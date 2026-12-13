"""
Internshala scraper — jobs and internships, both popular for fresher searches.

UNVERIFIED: built from Internshala's known general site structure (keyword-
slug URLs, server-rendered listing cards), but not confirmed against the
live site from this environment. If it returns 0 jobs, check logs/ for the
HTTP status/preview and the site's current URL pattern may have changed —
send that back so the URL/selectors can be corrected.
"""

from __future__ import annotations

from job_utils import JobRecord, build_short_search_combos, dedupe_jobs, retry
from profile import Profile
from scrapers.base import card_to_job, extract_by_patterns, fetch_html, soup_from_html, text

_LISTING_PATHS = ["jobs", "internships"]


def _scrape_one(path: str, term: str, location: str) -> list[JobRecord]:
    slug = term.lower().replace(" ", "-")
    url = f"https://internshala.com/{path}/{slug}-{path}"
    if location:
        url += f"-in-{location.lower().replace(' ', '-')}"

    try:
        html = fetch_html(url, label=f"internshala_{path}")
    except Exception as exc:  # noqa: BLE001
        print(f"[Internshala] fetch failed for '{url}': {exc}")
        return []

    soup = soup_from_html(html)
    jobs: list[JobRecord] = []

    for card in soup.select(".individual_internship, .internship_meta, [id^='internship_list']"):
        title_el = card.select_one(".job-internship-name, .heading_4_5, a.job-title-href")
        company_el = card.select_one(".company-name, .link_display_like_text")
        loc_el = card.select_one(".locations, .location_link")

        link_el = card.select_one("a[href*='/internship/'], a[href*='/job/']") or title_el
        link = link_el.get("href", url) if link_el else url
        if link.startswith("/"):
            link = "https://internshala.com" + link

        job = card_to_job(text(title_el), text(company_el), text(loc_el), link, text(card), source="Internshala")
        if job:
            jobs.append(job)

    if not jobs:
        jobs = extract_by_patterns(html, "https://internshala.com", "Internshala")

    return jobs


@retry()
def scrape_internshala(profile: Profile) -> list[JobRecord]:
    combos = build_short_search_combos(profile, max_combos=3)
    jobs: list[JobRecord] = []
    for path in _LISTING_PATHS:
        for term, location in combos:
            jobs.extend(_scrape_one(path, term, location))
    return dedupe_jobs(jobs)
