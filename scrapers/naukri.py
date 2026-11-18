"""Naukri.com scraper — JSON API first, HTML fallback. Query built from the user's profile."""

from __future__ import annotations

from datetime import datetime
from urllib.parse import quote_plus

from job_utils import JobRecord, build_short_search_combos, parse_relative_posted, retry, safe_str
from profile import Profile
from scrapers.base import (
    _request_headers,
    card_to_job,
    debug_response,
    extract_by_patterns,
    fetch_html,
    new_session,
    polite_delay,
    soup_from_html,
    text,
)

NAUKRI_V2_API = (
    "https://www.naukri.com/jobapi/v2/search"
    "?noOfResults=30&urlType=search_by_key_loc&searchType=adv"
    "&keyword={keyword}&location={location}"
)

NAUKRI_API_HEADERS = {
    "appid": "109",
    "systemid": "109",
    "Accept": "application/json",
    "Referer": "https://www.naukri.com/",
}


def _parse_naukri_list_item(item: dict) -> JobRecord | None:
    title = safe_str(item.get("post") or item.get("title") or item.get("jobTitle"))
    company = safe_str(item.get("companyName") or item.get("company"))
    location = safe_str(item.get("cityfield") or item.get("CONTADD1") or item.get("location"))
    link = safe_str(item.get("urlStr") or item.get("jdURL") or item.get("jobUrl"))
    if link and not link.startswith("http"):
        link = "https://www.naukri.com" + link

    salary = ""
    min_sal = item.get("minSal")
    max_sal = item.get("maxSal")
    if min_sal or max_sal:
        salary = f"{min_sal or 0}-{max_sal or 0} LPA"

    description = safe_str(item.get("jobDesc") or item.get("tupleDesc") or item.get("keywords"))
    footer = safe_str(item.get("addDate") or item.get("footer") or item.get("createdDate"))

    posted = None
    if footer:
        try:
            posted = datetime.strptime(footer.split(".")[0], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            posted = parse_relative_posted(footer)

    job = card_to_job(title, company, location, link, description, salary, source="Naukri")
    if job:
        job.posted_date = posted
        min_exp = item.get("minExp")
        try:
            job.required_experience_years = int(min_exp) if min_exp is not None else None
        except (TypeError, ValueError):
            pass
    return job


def _parse_naukri_api_payload(data: dict) -> list[JobRecord]:
    jobs: list[JobRecord] = []
    listings = data.get("list") or data.get("jobDetails") or data.get("jobs") or []
    if isinstance(data.get("data"), dict):
        listings = listings or data["data"].get("list") or data["data"].get("jobDetails") or []
    for item in listings:
        if isinstance(item, dict):
            job = _parse_naukri_list_item(item)
            if job:
                jobs.append(job)
    return jobs


def _scrape_naukri_api(combos: list[tuple[str, str]]) -> list[JobRecord]:
    jobs: list[JobRecord] = []
    seen = set()
    session = new_session(referer="https://www.naukri.com/")
    try:
        warm = session.get("https://www.naukri.com/", headers=_request_headers(session), timeout=30)
        debug_response("naukri_warmup", warm)
    except Exception as exc:  # noqa: BLE001
        print(f"[DEBUG naukri_warmup] failed: {exc}")

    for role, location in combos:
        url = NAUKRI_V2_API.format(keyword=quote_plus(role), location=quote_plus(location))
        try:
            polite_delay()
            resp = session.get(url, headers=_request_headers(session, NAUKRI_API_HEADERS), timeout=30)
            debug_response(f"naukri_{role}_{location}", resp)
            if resp.status_code != 200:
                continue
            for job in _parse_naukri_api_payload(resp.json()):
                key = job.apply_link or f"{job.company}_{job.title}"
                if key in seen:
                    continue
                seen.add(key)
                jobs.append(job)
        except Exception as exc:  # noqa: BLE001
            print(f"[DEBUG naukri_{role}_{location}] error: {exc}")

    return jobs


def _scrape_naukri_html(combos: list[tuple[str, str]]) -> list[JobRecord]:
    jobs: list[JobRecord] = []
    seen = set()
    session = new_session(referer="https://www.google.com/")

    for role, location in combos:
        slug_role = role.strip().lower().replace(" ", "-")
        slug_loc = location.strip().lower().replace(" ", "-")
        url = f"https://www.naukri.com/{slug_role}-jobs" + (f"-in-{slug_loc}" if slug_loc else "")
        try:
            html = fetch_html(url, session=session, label=f"naukri_html_{slug_role}")
            soup = soup_from_html(html)
            for container_sel, title_sel, company_sel, loc_sel in [
                (".srp-jobtuple-wrapper", ".title", ".comp-name", ".locWdth, .loc"),
                ("article.jobTuple", "a.title", ".comp-name", ".locWdth"),
            ]:
                for card in soup.select(container_sel):
                    title_el = card.select_one(title_sel)
                    if not title_el:
                        continue
                    link = title_el.get("href", url)
                    if link.startswith("/"):
                        link = "https://www.naukri.com" + link
                    if link in seen:
                        continue
                    seen.add(link)
                    job = card_to_job(
                        text(title_el), text(card.select_one(company_sel)),
                        text(card.select_one(loc_sel)), link, text(card), source="Naukri",
                    )
                    if job:
                        jobs.append(job)
            if not jobs:
                for job in extract_by_patterns(html, "https://www.naukri.com", "Naukri"):
                    if job.apply_link not in seen:
                        seen.add(job.apply_link)
                        jobs.append(job)
        except Exception as exc:  # noqa: BLE001
            print(f"[DEBUG naukri_html] {url}: {exc}")

    return jobs


@retry()
def scrape_naukri(profile: Profile) -> list[JobRecord]:
    combos = build_short_search_combos(profile)
    print(f"[Naukri] Trying JSON API for {len(combos)} keyword/location combos...")
    jobs = _scrape_naukri_api(combos)
    if jobs:
        return jobs
    print("[Naukri] API empty — trying HTML...")
    return _scrape_naukri_html(combos)
