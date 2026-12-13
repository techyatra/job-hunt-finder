"""
Unstop (formerly Dare2Compete) scraper — jobs, internships and hiring challenges.

UNVERIFIED: Unstop is a modern JS-rendered site; a plain HTTP fetch may see
a mostly-empty shell if listings are loaded client-side via an internal
API rather than server-rendered HTML. Built with a generic card/fallback
approach — if it returns consistently 0 while the HTTP status is 200 with
a large body, that's the likely reason, and would need the Playwright
(headless browser) approach instead, the same fix that got Naukri working.
"""

from __future__ import annotations

from job_utils import JobRecord, dedupe_jobs, primary_search_terms, retry
from profile import Profile
from scrapers.base import card_to_job, extract_by_patterns, fetch_html, soup_from_html, text


def _scrape_one_term(term: str) -> list[JobRecord]:
    url = f"https://unstop.com/jobs?searchTerm={term.lower().replace(' ', '+')}"
    try:
        html = fetch_html(url, label="unstop_html")
    except Exception as exc:  # noqa: BLE001
        print(f"[Unstop] fetch failed for '{term}': {exc}")
        return []

    soup = soup_from_html(html)
    jobs: list[JobRecord] = []

    for card in soup.select("[class*='opportunity-card'], .job-card, article"):
        title_el = card.select_one("h2, h3, .title, a")
        company_el = card.select_one(".company-name, .company, .organisation")
        loc_el = card.select_one(".location, .job-location")

        link_el = card.select_one("a[href*='/jobs/']") or title_el
        link = link_el.get("href", url) if link_el else url
        if link.startswith("/"):
            link = "https://unstop.com" + link

        job = card_to_job(text(title_el), text(company_el), text(loc_el), link, text(card), source="Unstop")
        if job:
            jobs.append(job)

    if not jobs:
        jobs = extract_by_patterns(html, "https://unstop.com", "Unstop")

    return jobs


@retry()
def scrape_unstop(profile: Profile) -> list[JobRecord]:
    terms = primary_search_terms(profile, max_terms=2)
    jobs: list[JobRecord] = []
    for term in terms:
        jobs.extend(_scrape_one_term(term))
    return dedupe_jobs(jobs)
