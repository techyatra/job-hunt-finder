"""
Apna (apna.co) scraper.

UNVERIFIED: Apna is primarily an app-first platform; its public web pages
may show limited results compared to the app, and may require sign-in for
full search. Built with the same pattern as other Indian city-job portals.
If it consistently returns 0, that likely means the site needs the app/
login rather than something wrong in the code — check logs/ for the actual
HTTP response before assuming so.
"""

from __future__ import annotations

from job_utils import JobRecord, build_short_search_combos, dedupe_jobs, retry
from profile import Profile
from scrapers.base import card_to_job, extract_by_patterns, fetch_html, soup_from_html, text


def _scrape_one(term: str, location: str) -> list[JobRecord]:
    slug = term.lower().replace(" ", "-")
    loc_slug = location.lower().replace(" ", "-") if location else "india"
    url = f"https://apna.co/jobs-in-{loc_slug}/{slug}-jobs"

    try:
        html = fetch_html(url, label="apna_html")
    except Exception as exc:  # noqa: BLE001
        print(f"[Apna] fetch failed for '{url}': {exc}")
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
            link = "https://apna.co" + link

        job = card_to_job(text(title_el), text(company_el), text(loc_el), link, text(card), source="Apna")
        if job:
            jobs.append(job)

    if not jobs:
        jobs = extract_by_patterns(html, "https://apna.co", "Apna")

    return jobs


@retry()
def scrape_apna(profile: Profile) -> list[JobRecord]:
    combos = build_short_search_combos(profile, max_combos=3)
    jobs: list[JobRecord] = []
    for term, location in combos:
        jobs.extend(_scrape_one(term, location))
    return dedupe_jobs(jobs)
