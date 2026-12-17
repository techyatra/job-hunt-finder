"""Shared helpers: the JobRecord type, filtering and match scoring against a Profile."""

from __future__ import annotations

import functools
import re
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Callable, Optional
from zoneinfo import ZoneInfo

import config
from dedup import fingerprint, identity_keys, location_terms, shared_links, unique_by_identity
from profile import Profile

IST = ZoneInfo(config.IST_TIMEZONE)

_EXP_MIN_PATTERN = re.compile(
    r"(?:minimum|min\.?|at\s+least|requires?)\s*(\d{1,2})\s*\+?\s*(?:years?|yrs?|yoe)", re.I
)
_EXP_PLUS_PATTERN = re.compile(r"\b(\d{1,2})\+\s*(?:years?|yrs?|yoe)\b", re.I)
_EXP_RANGE_PATTERN = re.compile(r"(\d{1,2})\s*[-–to]+\s*(\d{1,2})\s*\+?\s*(?:years?|yrs?|yoe)", re.I)


@dataclass
class JobRecord:
    """Normalized job row before scoring and writing to Excel."""

    title: str
    company: str
    location: str
    salary: str = ""
    posted_date: Optional[datetime] = None
    apply_link: str = ""
    description: str = ""
    source: str = ""
    notes: str = ""
    skills_matched: str = ""
    match_pct: int = 0
    required_experience_years: Optional[int] = None

    def combined_text(self) -> str:
        return f"{self.title} {self.company} {self.location} {self.description} {self.salary} {self.notes}"


def now_ist() -> datetime:
    return datetime.now(tz=IST)


def format_dt(dt: Optional[datetime]) -> str:
    if dt is None:
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=IST)
    else:
        dt = dt.astimezone(IST)
    return dt.strftime("%d-%m-%Y %H:%M")


def safe_str(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and str(value) == "nan":
        return ""
    return str(value).strip()


def contains_any(text: str, keywords: list[str]) -> bool:
    if not keywords:
        return False
    text_lower = text.lower()
    return any(k.lower() in text_lower for k in keywords if k)


def contains_any_word(text: str, keywords: list[str]) -> bool:
    """Like contains_any, but each keyword must appear as a whole word/phrase
    — so the alias "NCR" matches "Delhi NCR" but not "increase"."""
    for k in keywords:
        k = (k or "").strip()
        if k and re.search(r"(?<![a-z0-9])" + re.escape(k.lower()) + r"(?![a-z0-9])", text.lower()):
            return True
    return False


def dedup_key(company: str, title: str, location: str = "") -> str:
    """Name-based identity of a job — see dedup.fingerprint. Kept for
    callers that only have company + title."""
    return fingerprint(company, title, location)


def job_identity_keys(job: "JobRecord") -> list[str]:
    return identity_keys(job.company, job.title, job.location, job.apply_link)


def dedupe_jobs(jobs: list[JobRecord]) -> list[JobRecord]:
    """Drop jobs we've already seen in this list — same company + title
    (after normalizing punctuation, "Pvt Ltd", "Sr." etc.) or the same apply
    link (after stripping tracking parameters). Some sources return the same
    posting more than once (once per search location/term), and the same job
    often shows up on several portals."""
    skip = shared_links((fingerprint(j.company, j.title, j.location), j.apply_link) for j in jobs)
    return unique_by_identity(
        jobs, lambda j: identity_keys(j.company, j.title, j.location, j.apply_link, skip)
    )


def format_salary(min_amount, max_amount, currency: str = "", suffix: str = "") -> str:
    """'12000-40000 INR' from raw min/max values. Missing values arrive as
    None, '', 0 or float NaN (pandas) — none of those may leak into the
    sheet as text like 'nan-nan' or '12000.0-40000.0'."""

    def clean(value) -> str:
        if value is None:
            return ""
        if isinstance(value, float):
            if value != value or value <= 0:  # NaN or non-positive
                return ""
            return str(int(value)) if value.is_integer() else f"{value:g}"
        text_value = str(value).strip()
        if text_value.lower() in ("", "nan", "none", "0"):
            return ""
        return text_value

    low, high = clean(min_amount), clean(max_amount)
    if not low and not high:
        return ""
    amount = f"{low}-{high}" if low and high and low != high else (low or high)
    unit = " ".join(p for p in (safe_str(currency), suffix) if p and p.lower() != "nan")
    return f"{amount} {unit}".strip()


def clean_location(location: str) -> str:
    """Collapse repeated comma-separated segments some APIs return verbatim,
    e.g. 'Gurugram, India, Gurugram' -> 'Gurugram, India'."""
    if not location:
        return location
    parts = [p.strip() for p in location.split(",") if p.strip()]
    seen: set[str] = set()
    deduped = []
    for part in parts:
        key = part.lower()
        if key in seen:
            continue
        seen.add(key)
        deduped.append(part)
    return ", ".join(deduped)


def _parse_iso_datetime(text: str) -> Optional[datetime]:
    """'2026-12-17T10:30:00Z' / '2026-12-17T10:30:00+05:30' -> aware datetime."""
    if not re.match(r"^\d{4}-\d{2}-\d{2}t", text):
        return None
    try:
        dt = datetime.fromisoformat(text.upper().replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt.replace(tzinfo=IST) if dt.tzinfo is None else dt.astimezone(IST)


def parse_relative_posted(text: str) -> Optional[datetime]:
    if not text:
        return None
    t = text.strip().lower()
    now = now_ist()

    if "just now" in t or "today" in t or "few hours" in t or "just posted" in t:
        return now
    if "yesterday" in t:
        return now - timedelta(days=1)
    iso = _parse_iso_datetime(t)
    if iso is not None:
        return iso
    if "minute" in t:
        m = re.search(r"(\d+)", t)
        return now - timedelta(minutes=int(m.group(1))) if m else now
    if "hour" in t:
        m = re.search(r"(\d+)", t)
        return now - timedelta(hours=int(m.group(1))) if m else now
    if "day" in t:
        m = re.search(r"(\d+)", t)
        return now - timedelta(days=int(m.group(1))) if m else now
    if "week" in t:
        m = re.search(r"(\d+)", t)
        days = int(m.group(1)) * 7 if m else 7
        return now - timedelta(days=days)
    if "month" in t:
        m = re.search(r"(\d+)", t)
        months = int(m.group(1)) if m else 1
        return now - timedelta(days=30 * months)

    for fmt in ("%d-%m-%Y", "%Y-%m-%d", "%d %b %Y", "%b %d, %Y"):
        try:
            return datetime.strptime(t[:20].strip(), fmt).replace(tzinfo=IST)
        except ValueError:
            continue
    return None


def _parse_required_experience_years(text: str) -> Optional[int]:
    mins: list[int] = []
    for pattern in (_EXP_MIN_PATTERN, _EXP_PLUS_PATTERN, _EXP_RANGE_PATTERN):
        for m in pattern.finditer(text):
            mins.append(int(m.group(1)))
    return max(mins) if mins else None


def extract_skills_matched(text: str, profile: Profile) -> list[str]:
    text_lower = text.lower()
    matched = [s for s in profile.skills if s.lower() in text_lower]
    return list(dict.fromkeys(matched))


# Title words too generic to tell us anything about domain/specialty — stripped out
# before matching a role phrase, so "Senior Angular Developer" reduces to {"angular"}
# instead of requiring that exact 3-word phrase to appear verbatim in a listing.
_GENERIC_ROLE_WORDS = {
    "senior", "junior", "sr", "jr", "lead", "staff", "principal", "associate",
    "developer", "engineer", "programmer", "specialist", "architect", "manager",
    "technical", "software", "application", "applications", "full", "stack",
    "of", "and", "the", "for", "a", "an",
}
_WORD_PATTERN = re.compile(r"[a-zA-Z][a-zA-Z0-9+.#]*")


def _words(text: str) -> set[str]:
    # strip trailing dots so "Sr." counts as "sr" and "Developer." as "developer"
    # (a leading/inner dot, as in ".NET" or "node.js", is kept)
    return {w.lower().rstrip(".") for w in _WORD_PATTERN.findall(text)}


def _role_core_words(role: str) -> set[str]:
    """The words in a role phrase that actually distinguish it (drops generic title words)."""
    words = _words(role)
    core = {w for w in words if w not in _GENERIC_ROLE_WORDS and len(w) > 1}
    return core or words  # an all-generic role (rare) falls back to requiring every word


def role_matches(text: str, profile: Profile, title: str = "") -> bool:
    """
    True if the job's core domain words overlap with at least one of the
    candidate's role phrases — e.g. role "Senior Angular Developer" matches a
    listing titled "Frontend Developer (Angular)" because both reduce to the
    same core word "angular", even though neither phrase appears verbatim.

    When `title` is given separately, a match there is trusted outright; a
    match found only elsewhere in `text` (company/description/notes) is only
    trusted if at least one of the candidate's skills also shows up — a role
    whose core reduces to a single common word (e.g. "Java Developer" ->
    {"java"}) would otherwise match almost any posting that happens to
    mention that word in passing, even an unrelated ".NET" role whose
    description lists Java among "other technologies used here".
    """
    if title:
        title_words = _words(title)
        for role in profile.roles:
            core = _role_core_words(role)
            if core and core.issubset(title_words):
                return True
        text_words = _words(text)
        matched_skills = extract_skills_matched(text, profile)
        for role in profile.roles:
            core = _role_core_words(role)
            if not core or not core.issubset(text_words):
                continue
            # Corroboration must be independent of the word that triggered
            # the match itself — a skill like "Java" being both the role's
            # core word AND the matched skill isn't two pieces of evidence,
            # it's the same one counted twice (e.g. role "Java Developer"
            # reduces to {"java"}; a posting that mentions "Java" once,
            # anywhere, would otherwise "corroborate" itself).
            independent_skills = [s for s in matched_skills if s.lower() not in core]
            if independent_skills:
                return True
        return False

    text_words = _words(text)
    for role in profile.roles:
        core = _role_core_words(role)
        if core and core.issubset(text_words):
            return True
    return False


_SENIOR_TITLE_MARKERS = {
    "senior", "sr", "lead", "principal", "staff", "architect",
    "director", "head", "vp", "manager",
}


def title_signals_senior(title: str) -> bool:
    return bool(_words(title) & _SENIOR_TITLE_MARKERS)


def location_matches(job: JobRecord, profile: Profile) -> bool:
    if not profile.locations:
        return True
    text = f"{job.location} {job.description}"
    # "Gurugram" in the profile should also match a listing that says
    # "Gurgaon", "Bengaluru" should match "Bangalore", and so on.
    wanted = [term for loc in profile.locations for term in location_terms(loc)]
    if contains_any_word(text, wanted):
        return True
    if profile.wants_remote and contains_any(text, ["remote", "work from home", "wfh"]):
        return True
    return False


def exceeds_experience_budget(job: JobRecord, profile: Profile) -> bool:
    is_fresher_profile = profile.experience_years <= config.FRESHER_EXPERIENCE_THRESHOLD_YEARS

    # A title like ".NET Senior Software Engineer" is a hard no for a fresher
    # even if we can't parse an explicit years-required number out of the
    # description — many such postings rely on the title alone to signal it.
    if is_fresher_profile and title_signals_senior(job.title):
        return True

    required = job.required_experience_years
    if required is None:
        required = _parse_required_experience_years(job.combined_text())
        job.required_experience_years = required
    if required is None:
        return False

    tolerance = config.FRESHER_EXPERIENCE_TOLERANCE_YEARS if is_fresher_profile else config.EXPERIENCE_TOLERANCE_YEARS
    return required > profile.experience_years + tolerance


def compute_match_score(job: JobRecord, profile: Profile) -> int:
    """0-100ish match score — skills + role + location + experience fit + recency."""
    text = job.combined_text()

    matched_skills = extract_skills_matched(text, profile)
    job.skills_matched = ", ".join(matched_skills)

    score = 0
    if profile.skills:
        score += int(40 * min(len(matched_skills) / max(len(profile.skills) * 0.4, 1), 1))
    if role_matches(text, profile, title=job.title):
        score += 25
    if location_matches(job, profile):
        score += 20

    required = job.required_experience_years
    if required is None:
        required = _parse_required_experience_years(text)
        job.required_experience_years = required
    if required is not None:
        diff = abs(required - profile.experience_years)
        if diff <= 1:
            score += 10
        elif diff <= config.EXPERIENCE_TOLERANCE_YEARS:
            score += 4
    else:
        score += 5  # no stated requirement — don't penalize

    if job.posted_date:
        posted = job.posted_date
        if posted.tzinfo is None:
            posted = posted.replace(tzinfo=IST)
        age_hours = (now_ist() - posted.astimezone(IST)).total_seconds() / 3600
        if age_hours <= 24:
            score += 5
        elif age_hours <= 72:
            score += 2

    return max(0, min(100, score))


def rejection_reason(job: JobRecord, profile: Profile) -> Optional[str]:
    """
    None if the job passes every filter; otherwise a short tag naming which
    one rejected it (short_title / role / location / experience) — lets
    run.py report *why* a source's kept count is low instead of just the
    opaque "kept X/Y" number, which otherwise gives no way to tell a real
    bug from the filters correctly doing their job.
    """
    if not job.title or len(job.title) < 3:
        return "short_title"

    text = job.combined_text()

    if not role_matches(text, profile, title=job.title):
        return "role"
    if not location_matches(job, profile):
        return "location"
    if exceeds_experience_budget(job, profile):
        return "experience"
    return None


def passes_filters(job: JobRecord, profile: Profile) -> bool:
    """Keep only jobs relevant to the candidate's roles/location/experience."""
    if rejection_reason(job, profile) is not None:
        return False
    job.match_pct = compute_match_score(job, profile)
    return True


_NON_GEOGRAPHIC_LOCATION_TERMS = ("remote", "work from home", "wfh", "hybrid")


def build_search_combos(profile: Profile, max_combos: int = config.MAX_SEARCH_COMBOS_PER_SOURCE) -> list[tuple[str, str]]:
    """(role, location) pairs to query a portal with, capped to keep run time reasonable."""
    locations = [loc for loc in profile.locations if loc.strip().lower() not in _NON_GEOGRAPHIC_LOCATION_TERMS]
    locations = locations or [""]
    combos = [(role, loc) for role in profile.roles for loc in locations]
    return combos[:max_combos] if max_combos else combos


def primary_search_terms(profile: Profile, max_terms: int = 3) -> list[str]:
    """
    Short, keyword-style search terms — needed for portals that build a URL
    slug or a single-keyword query from the term (e.g. naukri.com/<slug>-jobs,
    cutshort.io/jobs/<slug>). A full role phrase like "Senior Angular
    Developer" makes a bad slug/keyword (most portals have no page for that
    exact phrase); its core word "angular" works far better. Prefers the
    candidate's skills (already short, e.g. "Angular", "Java") and falls back
    to each role's core word(s) if no skills are set.
    """
    if profile.skills:
        return profile.skills[:max_terms]
    terms: list[str] = []
    for role in profile.roles:
        for word in sorted(_role_core_words(role)):
            if word not in terms:
                terms.append(word)
        if len(terms) >= max_terms:
            break
    return terms[:max_terms] or profile.roles[:max_terms]


def build_short_search_combos(
    profile: Profile, max_combos: int = config.MAX_SEARCH_COMBOS_PER_SOURCE
) -> list[tuple[str, str]]:
    """Like build_search_combos, but using primary_search_terms() instead of
    the full role phrases — for slug/keyword-based portal searches."""
    locations = [loc for loc in profile.locations if loc.strip().lower() not in _NON_GEOGRAPHIC_LOCATION_TERMS]
    locations = locations or [""]
    terms = primary_search_terms(profile, max_terms=max(1, max_combos // max(len(locations), 1)))
    combos = [(term, loc) for term in terms for loc in locations]
    return combos[:max_combos] if max_combos else combos


def passes_recency(job: JobRecord, max_age_hours: int) -> bool:
    """
    True if the job is within max_age_hours, OR if we don't know its posted
    date at all (many portals don't reliably report one — we'd rather keep an
    undated job than silently drop it).
    """
    if job.posted_date is None:
        return True
    posted = job.posted_date
    posted = posted.replace(tzinfo=IST) if posted.tzinfo is None else posted.astimezone(IST)
    age_hours = (now_ist() - posted).total_seconds() / 3600
    return age_hours <= max_age_hours


def detect_spam_signals(job: JobRecord) -> str:
    """Flag common spammy/fake-posting phrases for you to double check —
    never used to filter anything out automatically, since it's a
    heuristic and can misfire on a legitimate listing."""
    text_lower = job.combined_text().lower()
    found = [phrase for phrase in config.SPAM_SIGNAL_PHRASES if phrase in text_lower]
    return ", ".join(found)


def job_to_row(job: JobRecord) -> dict:
    """JobRecord -> a plain dict keyed by config.SHEET_COLUMNS, ready for
    excel_writer to merge with history. Date Added / Applied? are filled in
    during that merge, not here, since only the merge step knows whether this
    job already existed."""
    return {
        "Job Title": job.title,
        "Company": job.company,
        "Location": job.location,
        "Salary (if shown)": job.salary,
        "Posted Date": format_dt(job.posted_date),
        "Apply Link": job.apply_link,
        "Skills Matched": job.skills_matched,
        "Match %": job.match_pct,
        "Source": job.source,
        "Caution Flags": detect_spam_signals(job),
        "Notes": job.notes,
    }


def retry(max_attempts: int = config.MAX_RETRIES, delay: int = config.RETRY_DELAY_SECONDS):
    def decorator(func: Callable):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            last_error = None
            for attempt in range(1, max_attempts + 1):
                try:
                    return func(*args, **kwargs)
                except Exception as exc:  # noqa: BLE001
                    last_error = exc
                    if attempt < max_attempts:
                        time.sleep(delay)
            raise last_error

        return wrapper

    return decorator


class RunLogger:
    def __init__(self):
        config.LOGS_DIR.mkdir(parents=True, exist_ok=True)
        stamp = now_ist().strftime("%Y-%m-%d_%H%M%S")
        self.path = config.LOGS_DIR / f"run_log_{stamp}.txt"
        self.lines: list[str] = []
        self.path.touch()

    def log(self, message: str) -> None:
        stamp = now_ist().strftime("%d-%m-%Y %H:%M:%S IST")
        line = f"[{stamp}] {message}"
        print(line)
        self.lines.append(line)
        # Written immediately, not just buffered, so a run killed partway
        # through (closed laptop, Ctrl+C) still leaves a usable log instead
        # of losing everything that was only ever in memory.
        with self.path.open("a", encoding="utf-8") as log_file:
            log_file.write(line + "\n")

    def save(self) -> None:
        self.path.write_text("\n".join(self.lines) + "\n", encoding="utf-8")
