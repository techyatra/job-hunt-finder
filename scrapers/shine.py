"""Shine.com scraper. Query built from the user's profile."""

from __future__ import annotations

from job_utils import JobRecord, build_short_search_combos, dedupe_jobs, retry
from profile import Profile
from scrapers.base import card_to_job, extract_by_patterns, fetch_html, soup_from_html, text


@retry()
def scrape_shine(profile: Profile) -> list[JobRecord]:
    # Shine's URLs are keyword slugs (shine.com/job-search/angular-jobs), so a
    # short term works far better than a full role phrase.
    jobs: list[JobRecord] = []
    combos = build_short_search_combos(profile, max_combos=3)

    for role, location in combos:
        slug_role = role.lower().replace(" ", "-")
        slug_loc = location.lower().replace(" ", "-") if location else ""
        url = f"https://www.shine.com/job-search/{slug_role}-jobs" + (f"-in-{slug_loc}" if slug_loc else "")
        try:
            html = fetch_html(url, label="shine_html")
        except Exception as exc:  # noqa: BLE001
            print(f"[Shine] fetch failed for {url}: {exc}")
            continue

        soup = soup_from_html(html)
        found_any = False
        for card in soup.select(".jobCard, li.jobs-list_item, article, .result-display__profile"):
            title_el = card.select_one("h2 a, .jobtitle, .cls_jobtitle")
            company_el = card.select_one(".company-name, .cls_compname")
            loc_el = card.select_one(".loc, .cls_loc")

            link = title_el.get("href", url) if title_el else url
            if link.startswith("/"):
                link = "https://www.shine.com" + link

            job = card_to_job(
                text(title_el), text(company_el), text(loc_el) or location, link, text(card), source="Shine",
            )
            if job:
                jobs.append(job)
                found_any = True

        if not found_any:
            jobs.extend(extract_by_patterns(html, "https://www.shine.com", "Shine"))

    return dedupe_jobs(jobs)
