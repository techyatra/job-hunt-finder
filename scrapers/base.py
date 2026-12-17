"""Shared HTTP fetch + HTML parsing helpers for portal scrapers."""

from __future__ import annotations

import random
import re
import time
from typing import Optional
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from job_utils import JobRecord, clean_location, parse_relative_posted, safe_str

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Safari/605.1.15",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:123.0) Gecko/20100101 Firefox/123.0",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
]


def get_random_headers(extra: Optional[dict[str, str]] = None) -> dict[str, str]:
    headers = {
        "User-Agent": random.choice(USER_AGENTS),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Language": "en-IN,en-US;q=0.9,en;q=0.8",
        "Accept-Encoding": "gzip, deflate",
        "Connection": "keep-alive",
        "Upgrade-Insecure-Requests": "1",
    }
    if extra:
        headers.update(extra)
    return headers


def polite_delay(min_s: float = 2.0, max_s: float = 5.0) -> None:
    time.sleep(random.uniform(min_s, max_s))


def debug_response(label: str, response: requests.Response) -> None:
    body = response.text or ""
    preview = body[:300].encode("ascii", errors="replace").decode("ascii") if body else "(empty body)"
    print(f"[DEBUG {label}] status={response.status_code} len={len(body)} preview={preview!r}")


def new_session(referer: Optional[str] = None) -> requests.Session:
    session = requests.Session()
    session.headers.update(get_random_headers())
    if referer:
        session.headers["Referer"] = referer
    return session


def _request_headers(
    session: Optional[requests.Session],
    extra_headers: Optional[dict[str, str]] = None,
    *,
    json_accept: bool = False,
) -> dict[str, str]:
    headers = dict(session.headers) if session is not None else get_random_headers()
    if json_accept:
        headers["Accept"] = "application/json, text/plain, */*"
    if extra_headers:
        headers.update(extra_headers)
    return headers


def fetch_html(
    url: str,
    timeout: int = 30,
    session: Optional[requests.Session] = None,
    extra_headers: Optional[dict[str, str]] = None,
    label: str = "fetch",
) -> str:
    polite_delay()
    headers = _request_headers(session, extra_headers)
    client = session or requests
    response = client.get(url, headers=headers, timeout=timeout)
    debug_response(label, response)
    # A portal that says "too many requests" (429) or "busy" (503) usually
    # tells us how long to wait. Wait that long (capped) and try once more,
    # instead of hammering it again 5 seconds later and getting blocked
    # for the rest of the run.
    if response.status_code in RATE_LIMIT_STATUSES:
        wait = retry_after_seconds(response)
        print(f"[{label}] rate-limited (HTTP {response.status_code}) — waiting {wait:.0f}s before one retry")
        time.sleep(wait)
        response = client.get(url, headers=headers, timeout=timeout)
        debug_response(label, response)
    response.raise_for_status()
    return response.text


RATE_LIMIT_STATUSES = (429, 503)
MAX_RATE_LIMIT_WAIT_SECONDS = 60
DEFAULT_RATE_LIMIT_WAIT_SECONDS = 20


def retry_after_seconds(response) -> float:
    """Seconds to wait from a Retry-After header (seconds, or an HTTP date),
    falling back to a default and never more than the cap."""
    raw = (getattr(response, "headers", None) or {}).get("Retry-After", "")
    wait: float = DEFAULT_RATE_LIMIT_WAIT_SECONDS
    if raw:
        raw = str(raw).strip()
        if raw.isdigit():
            wait = float(raw)
        else:
            try:
                from email.utils import parsedate_to_datetime
                from datetime import datetime, timezone

                when = parsedate_to_datetime(raw)
                wait = max(0.0, (when - datetime.now(timezone.utc)).total_seconds())
            except (TypeError, ValueError):
                pass
    return min(max(wait, 1.0), MAX_RATE_LIMIT_WAIT_SECONDS)


def soup_from_html(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "lxml")


def text(el) -> str:
    return safe_str(el.get_text(" ", strip=True) if el else "")


def guess_posted_from_card(card_text: str):
    return parse_relative_posted(card_text)


def card_to_job(
    title: str,
    company: str,
    location: str,
    link: str,
    card_text: str = "",
    salary: str = "",
    source: str = "",
) -> Optional[JobRecord]:
    if not title or len(title) < 3:
        return None
    return JobRecord(
        title=title,
        company=company or "Unknown",
        location=clean_location(location) or "",
        salary=salary,
        posted_date=guess_posted_from_card(card_text),
        apply_link=link,
        description=card_text,
        source=source,
    )


def extract_by_patterns(html: str, base_url: str, source: str) -> list[JobRecord]:
    """Generic fallback parser for job listing pages whose markup we don't special-case."""
    soup = soup_from_html(html)
    jobs: list[JobRecord] = []
    seen = set()

    job_link_patterns = re.compile(r"(job|jobs|career|opening|vacancy|position|/j/)", re.I)

    for a in soup.find_all("a", href=True):
        href = a["href"]
        if not job_link_patterns.search(href):
            continue
        title = text(a)
        if len(title) < 5 or len(title) > 120:
            continue
        link = urljoin(base_url, href)
        if link in seen:
            continue
        seen.add(link)

        parent = a.find_parent(["article", "li", "div", "section"])
        card_text = text(parent) if parent else title
        company = ""
        location = ""
        if parent:
            parts = [p.strip() for p in re.split(r"[\n|•]", card_text) if p.strip()]
            if len(parts) >= 2:
                company = parts[1][:80]
            if len(parts) >= 3:
                location = parts[2][:80]

        job = card_to_job(title, company, location, link, card_text, source=source)
        if job:
            jobs.append(job)

    return jobs[:40]
