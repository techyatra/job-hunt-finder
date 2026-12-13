"""
Wellfound (formerly AngelList Talent) scraper.

LOW CONFIDENCE: Wellfound is known to aggressively bot-block scraping
(DataDome-style protection) — this was flagged even in the tool this
project is based on ("Wellfound 403 — bot blocked — always 0 jobs").
This is still worth having as a best-effort attempt since protections
change, but don't be surprised if it reliably returns 0; that's expected,
not a bug to chase.
"""

from __future__ import annotations

from job_utils import JobRecord, dedupe_jobs, primary_search_terms, retry
from profile import Profile
from scrapers.base import card_to_job, extract_by_patterns, fetch_html, soup_from_html, text


def _scrape_one_term(term: str) -> list[JobRecord]:
    url = f"https://wellfound.com/jobs?q={term.lower().replace(' ', '+')}"
    try:
        html = fetch_html(url, label="wellfound_html")
    except Exception as exc:  # noqa: BLE001
        print(f"[Wellfound] fetch failed for '{term}': {exc}")
        return []

    soup = soup_from_html(html)
    jobs: list[JobRecord] = []

    for card in soup.select("[data-test='StartupResult'], .job-listing, .styles_component__"):
        title_el = card.select_one("[data-test='job-title'], .title, h2, h3")
        company_el = card.select_one("[data-test='startup-name'], .company-name")
        loc_el = card.select_one(".location, [data-test='job-location']")

        link_el = card.select_one("a[href*='/jobs/']") or title_el
        link = link_el.get("href", url) if link_el else url
        if link.startswith("/"):
            link = "https://wellfound.com" + link

        job = card_to_job(text(title_el), text(company_el), text(loc_el), link, text(card), source="Wellfound")
        if job:
            jobs.append(job)

    if not jobs:
        jobs = extract_by_patterns(html, "https://wellfound.com", "Wellfound")

    return jobs


@retry()
def scrape_wellfound(profile: Profile) -> list[JobRecord]:
    terms = primary_search_terms(profile, max_terms=2)
    jobs: list[JobRecord] = []
    for term in terms:
        jobs.extend(_scrape_one_term(term))
    return dedupe_jobs(jobs)
