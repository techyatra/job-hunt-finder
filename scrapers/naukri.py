"""
Naukri.com scraper — JSON API, then plain-HTML, then a headless-browser
(Playwright) fallback. Query built from the user's profile.

Naukri actively fights scrapers (bot detection on the API/HTML paths is
common and documented even by the tool this one is based on), so this is
the portal most likely to need the Playwright tier to get anything at all.
"""

from __future__ import annotations

import random
import re
from math import ceil
from datetime import datetime
from urllib.parse import quote_plus, urljoin

import config
from job_utils import IST, JobRecord, build_short_search_combos, parse_relative_posted, retry, safe_str
from profile import Profile
from scrapers.base import (
    USER_AGENTS,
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

NAUKRI_CARD_SELECTORS = [
    (".srp-jobtuple-wrapper", ".title", ".comp-name", ".locWdth, .loc"),
    ("article.jobTuple", "a.title", ".comp-name", ".locWdth"),
    (".cust-job-tuple", ".title", ".comp-name", ".loc"),
]

NAUKRI_V3_API = "https://www.naukri.com/jobapi/v3/search"
NAUKRI_RESULTS_PER_PAGE = 20

NAUKRI_API_HEADERS = {
    "appid": "109",
    "systemid": "Naukri",
    "Accept": "application/json",
    "Referer": "https://www.naukri.com/",
}


def _generate_nkparam(page: str = "srp") -> str:
    """Create the request token required by Naukri's current search API.

    Naukri does not publish this as a public API. The token implementation is
    maintained by python-jobspy, which is already a project dependency and is
    also the implementation used by its Naukri scraper.
    """
    try:
        from jobspy.naukri.util import generate_nkparam
    except ImportError as exc:  # pragma: no cover - guarded by requirements.txt
        raise RuntimeError(
            "The installed python-jobspy is too old for Naukri v3 support. "
            "Upgrade dependencies with: pip install -r requirements.txt"
        ) from exc
    return generate_nkparam(page)


def _naukri_location(item: dict) -> str:
    placeholders = item.get("placeholders") or []
    for placeholder in placeholders:
        if not isinstance(placeholder, dict):
            continue
        if safe_str(placeholder.get("type")).lower() == "location":
            return safe_str(placeholder.get("label"))
    return safe_str(item.get("cityfield") or item.get("location") or item.get("jobLocation"))


def _naukri_posted_date(item: dict):
    created = item.get("createdDate")
    if isinstance(created, (int, float)):
        # v3 returns Unix milliseconds; accepting seconds keeps this parser
        # compatible with older cached/test payloads too.
        timestamp = created / 1000 if created > 10_000_000_000 else created
        try:
            return datetime.fromtimestamp(timestamp, tz=IST)
        except (OverflowError, OSError, ValueError):
            pass

    footer = safe_str(item.get("footerPlaceholderLabel") or item.get("addDate"))
    if footer:
        return parse_relative_posted(footer)
    return None


def _naukri_experience(item: dict):
    raw = safe_str(item.get("minimumExperience") or item.get("minExp"))
    if not raw:
        raw = safe_str(item.get("experienceText"))
    match = re.search(r"\d+(?:\.\d+)?", raw)
    return int(float(match.group(0))) if match else None


def _parse_naukri_list_item(item: dict) -> JobRecord | None:
    title = safe_str(item.get("post") or item.get("title") or item.get("jobTitle"))
    company = safe_str(item.get("companyName") or item.get("company"))
    location = _naukri_location(item)
    link = safe_str(item.get("urlStr") or item.get("jdURL") or item.get("jobUrl"))
    if link:
        # Naukri returns both absolute URLs and relative paths depending on
        # which response tier answered.  urljoin handles both forms and also
        # avoids malformed URLs for protocol-relative values (//...).
        link = urljoin("https://www.naukri.com", link)

    salary = ""
    salary_detail = item.get("salaryDetail") or {}
    if isinstance(salary_detail, dict) and not salary_detail.get("hideSalary"):
        min_sal = salary_detail.get("minimumSalary")
        max_sal = salary_detail.get("maximumSalary")
        if min_sal or max_sal:
            salary = f"{min_sal or 0}-{max_sal or 0} {safe_str(salary_detail.get('currency'))}".strip()
    else:
        min_sal = item.get("minSal")
        max_sal = item.get("maxSal")
        if min_sal or max_sal:
            salary = f"{min_sal or 0}-{max_sal or 0} LPA"

    description = safe_str(
        item.get("jobDescription")
        or item.get("jobDesc")
        or item.get("tupleDesc")
        or item.get("keywords")
        or item.get("tagsAndSkills")
    )

    job = card_to_job(title, company, location, link, description, salary, source="Naukri")
    if job:
        job.posted_date = _naukri_posted_date(item)
        job.required_experience_years = _naukri_experience(item)
    return job


def _parse_naukri_api_payload(data: dict) -> list[JobRecord]:
    jobs: list[JobRecord] = []
    listings = data.get("jobDetails") or data.get("list") or data.get("jobs") or []
    if isinstance(data.get("data"), dict):
        listings = (
            listings
            or data["data"].get("jobDetails")
            or data["data"].get("list")
            or data["data"].get("jobs")
            or []
        )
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
        page = 1
        total_pages = 1
        seen_pages: set[tuple[str, ...]] = set()
        while page <= total_pages:
            params = {
                "noOfResults": NAUKRI_RESULTS_PER_PAGE,
                "urlType": "search_by_keyword",
                "searchType": "adv",
                "keyword": role,
                "location": location,
                "pageNo": page,
                "jobAge": max(1, ceil(config.HOURS_LOOKBACK / 24)),
                "sort": "f",
            }
            try:
                polite_delay()
                headers = _request_headers(session, NAUKRI_API_HEADERS, json_accept=True)
                headers["nkparam"] = _generate_nkparam("srp")
                resp = session.get(NAUKRI_V3_API, params=params, headers=headers, timeout=30)
                debug_response(f"naukri_{role}_{location}_page_{page}", resp)
                if resp.status_code != 200:
                    print(
                        f"[Naukri] API page {page} for {role}/{location} returned "
                        f"HTTP {resp.status_code}; stopping this query."
                    )
                    break

                payload = resp.json()
                page_jobs = _parse_naukri_api_payload(payload)
                page_keys = tuple(
                    job.apply_link or f"{job.company}_{job.title}" for job in page_jobs
                )
                if not page_jobs or page_keys in seen_pages:
                    break
                seen_pages.add(page_keys)

                total_jobs = int(payload.get("noOfJobs") or 0)
                total_pages = max(1, ceil(total_jobs / NAUKRI_RESULTS_PER_PAGE))
                for job in page_jobs:
                    key = job.apply_link or f"{job.company}_{job.title}"
                    if key in seen:
                        continue
                    seen.add(key)
                    jobs.append(job)
                print(
                    f"[Naukri] {role}/{location}: page {page}/{total_pages}, "
                    f"{len(page_jobs)} jobs"
                )
                page += 1
            except Exception as exc:  # noqa: BLE001
                print(f"[DEBUG naukri_{role}_{location}_page_{page}] error: {exc}")
                break

    return jobs


def _slug_url(term: str, location: str) -> str:
    slug_term = term.strip().lower().replace(" ", "-")
    slug_loc = location.strip().lower().replace(" ", "-")
    return f"https://www.naukri.com/{slug_term}-jobs" + (f"-in-{slug_loc}" if slug_loc else "")


def _parse_naukri_cards(html: str, url: str, seen: set) -> list[JobRecord]:
    """Shared card-parsing logic for both the plain-HTML fetch and the
    Playwright-rendered HTML — Naukri's markup is the same either way."""
    jobs: list[JobRecord] = []
    soup = soup_from_html(html)
    for container_sel, title_sel, company_sel, loc_sel in NAUKRI_CARD_SELECTORS:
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
    return jobs


def _scrape_naukri_html(combos: list[tuple[str, str]]) -> list[JobRecord]:
    jobs: list[JobRecord] = []
    seen: set = set()
    session = new_session(referer="https://www.google.com/")

    for term, location in combos:
        url = _slug_url(term, location)
        try:
            html = fetch_html(url, session=session, label=f"naukri_html_{term}")
            jobs.extend(_parse_naukri_cards(html, url, seen))
        except Exception as exc:  # noqa: BLE001
            print(f"[DEBUG naukri_html] {url}: {exc}")

    return jobs


def _scrape_naukri_playwright(combos: list[tuple[str, str]]) -> list[JobRecord]:
    """
    Last resort: render the page in a real (headless) browser. Naukri's API
    and plain-HTML paths frequently come back empty for bot-shaped requests;
    a rendered browser session with a normal user-agent gets past that far
    more often, at the cost of being much slower.
    """
    jobs: list[JobRecord] = []
    seen: set = set()

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("[Naukri] Playwright not installed — skipping (pip install playwright && playwright install chromium)")
        return jobs

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--disable-blink-features=AutomationControlled"],
        )
        context = browser.new_context(user_agent=random.choice(USER_AGENTS), locale="en-IN")
        context.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        page = context.new_page()

        for term, location in combos:
            url = _slug_url(term, location)
            try:
                print(f"[Naukri] Playwright loading {url}")
                polite_delay()
                page.goto(url, wait_until="domcontentloaded", timeout=90000)
                page.wait_for_timeout(5000)
                page.mouse.wheel(0, 1500)
                page.wait_for_timeout(3000)

                for sel, *_ in NAUKRI_CARD_SELECTORS:
                    try:
                        page.wait_for_selector(sel, timeout=8000)
                        break
                    except Exception:  # noqa: BLE001
                        continue

                jobs.extend(_parse_naukri_cards(page.content(), url, seen))
            except Exception as exc:  # noqa: BLE001
                print(f"[Naukri] Playwright error for {url}: {exc}")

        browser.close()

    return jobs


@retry()
def scrape_naukri(profile: Profile) -> list[JobRecord]:
    combos = build_short_search_combos(profile)
    print(f"[Naukri] Trying JSON API for {len(combos)} keyword/location combos...")
    jobs = _scrape_naukri_api(combos)
    if jobs:
        return jobs

    print("[Naukri] API empty — trying plain HTML...")
    jobs = _scrape_naukri_html(combos)
    if jobs:
        return jobs

    print("[Naukri] Plain HTML empty too — trying headless-browser fallback...")
    return _scrape_naukri_playwright(combos)
