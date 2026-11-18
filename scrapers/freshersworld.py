"""Freshersworld scraper. Query built from the user's profile (best for entry-level roles)."""

from __future__ import annotations

import re

from job_utils import JobRecord, build_short_search_combos, dedupe_jobs, retry
from profile import Profile
from scrapers.base import card_to_job, fetch_html, new_session, soup_from_html, text

SKIP_TITLES = {"view & apply", "apply now", "view job", "read more"}


def _title_from_link(link: str) -> str:
    slug = link.rstrip("/").split("/")[-1]
    slug = re.sub(r"-\d+$", "", slug)
    return slug.replace("-", " ").strip().title()[:120]


def _parse_freshersworld(html: str, role_hint: str) -> list[JobRecord]:
    jobs: list[JobRecord] = []
    soup = soup_from_html(html)
    seen = set()

    for a in soup.select("a[href*='/jobs/']"):
        link = a.get("href", "")
        if not link or "jobsearch" in link:
            continue
        if link.startswith("/"):
            link = "https://www.freshersworld.com" + link
        if link in seen:
            continue

        title = text(a)
        if title.lower() in SKIP_TITLES or len(title) < 4:
            title = _title_from_link(link)

        parent = a.find_parent(["div", "li", "article", "tr"])
        card_text = text(parent) if parent else title

        company_el = parent.select_one(".company-name, .company, .employer, .comp-name") if parent else None
        loc_el = parent.select_one(".location, .loc, .job-location") if parent else None
        company = text(company_el) or "Unknown"
        if company.lower().startswith("a client of"):
            company = "Via Freshersworld"

        seen.add(link)
        job = card_to_job(title, company, text(loc_el), link, card_text, source="Freshersworld")
        if job and job.title.lower() not in SKIP_TITLES:
            jobs.append(job)

    return jobs[:30]


@retry()
def scrape_freshersworld(profile: Profile) -> list[JobRecord]:
    # Freshersworld's URLs are keyword slugs too — short term, not a full role phrase.
    jobs: list[JobRecord] = []
    session = new_session(referer="https://www.google.com/")
    combos = build_short_search_combos(profile, max_combos=3)

    for role, location in combos:
        slug = role.lower().replace(" ", "-")
        url = f"https://www.freshersworld.com/jobs/jobsearch/{slug}-jobs?eid=1"
        if location:
            url += f"&location={location.lower().replace(' ', '-')}"
        try:
            html = fetch_html(url, session=session, label="freshersworld_html")
            jobs.extend(_parse_freshersworld(html, role))
        except Exception as exc:  # noqa: BLE001
            print(f"[Freshersworld] failed for {url}: {exc}")

    return dedupe_jobs(jobs)
