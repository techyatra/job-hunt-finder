"""Cutshort.io scraper. Query built from the user's profile."""

from __future__ import annotations

import re

from job_utils import JobRecord, dedupe_jobs, primary_search_terms, retry
from profile import Profile
from scrapers.base import card_to_job, extract_by_patterns, fetch_html, soup_from_html, text

# Cutshort's real listing pages are /job/<slug> (singular). The search page
# also links to /jobs/... category/navigation pages, which the old generic
# fallback parser was mistaking for job postings (reported as 23 raw jobs,
# 0 kept — all were navigation links, not actual listings).
_CUTSHORT_JOB_LINK = re.compile(r"/job/[^/?#]+/?$", re.IGNORECASE)


def _is_job_link(link: str) -> bool:
    return bool(_CUTSHORT_JOB_LINK.search(link.split("?", 1)[0]))


def _scrape_one_term(term: str) -> list[JobRecord]:
    url = f"https://cutshort.io/jobs/{term.lower().replace(' ', '-')}"
    try:
        html = fetch_html(url, label="cutshort_html")
    except Exception as exc:  # noqa: BLE001
        print(f"[Cutshort] fetch failed for '{term}': {exc}")
        return []

    soup = soup_from_html(html)
    jobs: list[JobRecord] = []

    for card in soup.select("[data-test='job-card'], .job-card, .job-tile, article"):
        title_el = card.select_one("h2, h3, .job-title, a")
        company_el = card.select_one(".company-name, .company")
        loc_el = card.select_one(".location, .job-location")

        link_el = card.select_one("a[href]")
        link = link_el.get("href", "") if link_el else ""
        if link.startswith("/"):
            link = "https://cutshort.io" + link
        if not _is_job_link(link):
            continue

        job = card_to_job(text(title_el), text(company_el), text(loc_el), link, text(card), source="Cutshort")
        if job:
            jobs.append(job)

    if not jobs:
        # Structured selectors found nothing (page markup may have changed) —
        # fall back to the generic link-pattern extractor, but still require
        # the real /job/<slug> pattern so nav-menu links don't sneak back in.
        jobs = [j for j in extract_by_patterns(html, "https://cutshort.io", "Cutshort") if _is_job_link(j.apply_link)]

    return jobs


@retry()
def scrape_cutshort(profile: Profile) -> list[JobRecord]:
    # Cutshort's URLs are tech-keyword slugs (cutshort.io/jobs/java,
    # cutshort.io/jobs/angular) — a full role phrase like "Senior Angular
    # Developer" doesn't correspond to a real page there.
    terms = primary_search_terms(profile, max_terms=3)
    jobs: list[JobRecord] = []
    for term in terms:
        jobs.extend(_scrape_one_term(term))
    return dedupe_jobs(jobs)
