"""Foundit (Monster India) scraper — middleware JSON API. Query built from the user's profile."""

from __future__ import annotations

from urllib.parse import quote_plus, urlencode

from job_utils import JobRecord, build_search_combos, parse_relative_posted, retry, safe_str
from profile import Profile
from scrapers.base import _request_headers, card_to_job, debug_response, new_session, polite_delay

FOUNDIT_SRP = "https://www.foundit.in/srp/results"
FOUNDIT_API = "https://www.foundit.in/middleware/jobsearch"


def _parse_foundit_api_item(item: dict) -> JobRecord | None:
    title = safe_str(item.get("title"))
    company = safe_str(item.get("companyName") or item.get("company"))
    location = safe_str(item.get("locations"))
    link = safe_str(item.get("seoJdUrl") or item.get("jdUrl") or item.get("jobDetailUrl"))
    if link and not link.startswith("http"):
        link = "https://www.foundit.in" + link

    min_sal = (item.get("minimumSalary") or {}).get("absoluteValue")
    max_sal = (item.get("maximumSalary") or {}).get("absoluteValue")
    salary = f"{min_sal}-{max_sal} INR" if min_sal or max_sal else ""

    description = safe_str(item.get("skills") or item.get("companyProfile") or item.get("title"))
    posted = parse_relative_posted(safe_str(item.get("updatedAt") or item.get("createdAt")))

    job = card_to_job(title, company, location, link, description, salary, source="Foundit")
    if job:
        job.posted_date = posted
        min_exp = (item.get("minimumExperience") or {}).get("years")
        try:
            job.required_experience_years = int(min_exp) if min_exp is not None else None
        except (TypeError, ValueError):
            pass
    return job


def _parse_foundit_api_payload(data: dict) -> list[JobRecord]:
    jobs: list[JobRecord] = []
    response = data.get("jobSearchResponse") or (data.get("data") or {}).get("jobSearchResponse") or {}
    for item in response.get("data") or []:
        if isinstance(item, dict) and not item.get("type"):
            job = _parse_foundit_api_item(item)
            if job and job.title and job.apply_link:
                jobs.append(job)
    return jobs


@retry()
def scrape_foundit(profile: Profile) -> list[JobRecord]:
    session = new_session(referer="https://www.foundit.in/")
    seen = set()
    jobs: list[JobRecord] = []

    try:
        session.get("https://www.foundit.in/", timeout=30)
    except Exception as exc:  # noqa: BLE001
        print(f"[Foundit] warmup failed: {exc}")

    combos = build_search_combos(profile, max_combos=4)
    for role, location in combos:
        params = {"query": role, "locations": location or "India", "start": 0, "sort": 1, "limit": 20}
        url = f"{FOUNDIT_API}?{urlencode(params, quote_via=quote_plus)}"
        try:
            polite_delay()
            resp = session.get(
                url,
                headers=_request_headers(
                    session,
                    {
                        "Accept": "application/json",
                        "Referer": FOUNDIT_SRP,
                        "Origin": "https://www.foundit.in",
                        "x-source-site-context": "rexmonster",
                        "x-language-code": "EN",
                    },
                    json_accept=True,
                ),
                timeout=30,
            )
            debug_response(f"foundit_{role}_{location}", resp)
            if resp.status_code != 200:
                continue
            for job in _parse_foundit_api_payload(resp.json()):
                key = job.apply_link or f"{job.company}_{job.title}"
                if key in seen:
                    continue
                seen.add(key)
                jobs.append(job)
        except Exception as exc:  # noqa: BLE001
            print(f"[Foundit] API error: {exc}")

    return jobs
