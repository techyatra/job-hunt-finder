"""
WorkIndia scraper.

UNVERIFIED: WorkIndia is primarily an app-first platform (blue-collar/
early-career focused); its public web search pages may be limited compared
to the app. Built with the same city+keyword slug pattern as other Indian
portals — if it consistently returns 0, the site may require the app/login
for search and isn't a good scraping target; check logs/ for what the
actual HTTP response looked like before assuming the code is wrong.
"""

from __future__ import annotations

from job_utils import JobRecord, build_short_search_combos, dedupe_jobs, retry
from profile import Profile
from scrapers.base import card_to_job, extract_by_patterns, fetch_html, soup_from_html, text


def _scrape_one(term: str, location: str) -> list[JobRecord]:
    slug = term.lower().replace(" ", "-")
    url = f"https://www.workindia.in/jobs/{slug}-jobs"
    if location:
        url += f"-in-{location.lower().replace(' ', '-')}"

    try:
        html = fetch_html(url, label="workindia_html")
    except Exception as exc:  # noqa: BLE001
        print(f"[WorkIndia] fetch failed for '{url}': {exc}")
        return []

    soup = soup_from_html(html)
    jobs: list[JobRecord] = []

    for card in soup.select(".job-card, .job-listing, article, [class*='JobCard']"):
        title_el = card.select_one("h2, h3, .job-title, a")
        company_el = card.select_one(".company-name, .company")
        loc_el = card.select_one(".location, .job-location")

        link_el = card.select_one("a[href*='/job/']") or title_el
        link = link_el.get("href", url) if link_el else url
        if link.startswith("/"):
            link = "https://www.workindia.in" + link

        job = card_to_job(text(title_el), text(company_el), text(loc_el), link, text(card), source="WorkIndia")
        if job:
            jobs.append(job)

    if not jobs:
        jobs = extract_by_patterns(html, "https://www.workindia.in", "WorkIndia")

    return jobs


@retry()
def scrape_workindia(profile: Profile) -> list[JobRecord]:
    combos = build_short_search_combos(profile, max_combos=3)
    jobs: list[JobRecord] = []
    for term, location in combos:
        jobs.extend(_scrape_one(term, location))
    return dedupe_jobs(jobs)
