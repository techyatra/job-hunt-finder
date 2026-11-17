"""Cutshort.io scraper. Query built from the user's profile."""

from __future__ import annotations

from job_utils import JobRecord, retry
from profile import Profile
from scrapers.base import card_to_job, extract_by_patterns, fetch_html, soup_from_html, text


@retry()
def scrape_cutshort(profile: Profile) -> list[JobRecord]:
    term = (profile.roles[:1] or ["developer"])[0]
    url = f"https://cutshort.io/jobs/{term.lower().replace(' ', '-')}"
    try:
        html = fetch_html(url, label="cutshort_html")
    except Exception as exc:  # noqa: BLE001
        print(f"[Cutshort] fetch failed: {exc}")
        return []

    soup = soup_from_html(html)
    jobs: list[JobRecord] = []

    for card in soup.select("[data-test='job-card'], .job-card, .job-tile, article"):
        title_el = card.select_one("h2, h3, .job-title, a")
        company_el = card.select_one(".company-name, .company")
        loc_el = card.select_one(".location, .job-location")

        link_el = card.select_one("a[href*='/job/']") or title_el
        link = link_el.get("href", url) if link_el else url
        if link.startswith("/"):
            link = "https://cutshort.io" + link

        job = card_to_job(text(title_el), text(company_el), text(loc_el), link, text(card), source="Cutshort")
        if job:
            jobs.append(job)

    if not jobs:
        jobs = extract_by_patterns(html, "https://cutshort.io", "Cutshort")

    return jobs
