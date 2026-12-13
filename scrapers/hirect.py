"""
Hirect scraper.

LOWEST CONFIDENCE of the new portals: Hirect is a chat-based, app-first
direct-hiring platform with minimal public web presence by design (its
whole model is matching happens inside the app). This is a best-effort
attempt at whatever public web search exists; it may legitimately have
nothing to scrape. If it returns 0 every time, that's an expected outcome
for this kind of platform, not necessarily a bug.
"""

from __future__ import annotations

from job_utils import JobRecord, dedupe_jobs, primary_search_terms, retry
from profile import Profile
from scrapers.base import card_to_job, extract_by_patterns, fetch_html, soup_from_html, text


def _scrape_one_term(term: str) -> list[JobRecord]:
    url = f"https://hirect.in/jobs?keyword={term.lower().replace(' ', '+')}"
    try:
        html = fetch_html(url, label="hirect_html")
    except Exception as exc:  # noqa: BLE001
        print(f"[Hirect] fetch failed for '{term}': {exc}")
        return []

    soup = soup_from_html(html)
    jobs: list[JobRecord] = []

    for card in soup.select(".job-card, .job-listing, article"):
        title_el = card.select_one("h2, h3, .job-title, a")
        company_el = card.select_one(".company-name, .company")
        loc_el = card.select_one(".location, .job-location")

        link_el = card.select_one("a[href*='/job/']") or title_el
        link = link_el.get("href", url) if link_el else url
        if link.startswith("/"):
            link = "https://hirect.in" + link

        job = card_to_job(text(title_el), text(company_el), text(loc_el), link, text(card), source="Hirect")
        if job:
            jobs.append(job)

    if not jobs:
        jobs = extract_by_patterns(html, "https://hirect.in", "Hirect")

    return jobs


@retry()
def scrape_hirect(profile: Profile) -> list[JobRecord]:
    terms = primary_search_terms(profile, max_terms=2)
    jobs: list[JobRecord] = []
    for term in terms:
        jobs.extend(_scrape_one_term(term))
    return dedupe_jobs(jobs)
