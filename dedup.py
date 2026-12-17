"""
Job identity: decides when two rows are "the same job", so the Excel file
never holds the same posting twice.

A job is the same as another if EITHER of these match:

1. Its fingerprint: normalized company + normalized title. Normalizing
   strips case, punctuation, legal suffixes ("Pvt Ltd", "Limited", "Inc"),
   and noise words portals add to titles ("Urgent", "(Remote)",
   "Immediate Joiner"), and treats "Sr." as "Senior". So
   "Infosys Ltd / Sr. Java Developer - Urgent Hiring" and
   "Infosys Limited / Senior Java Developer" are one job.
   When the company is missing ("Unknown", common on Shine), the location
   is added to the fingerprint, so two different unnamed companies'
   "Java Developer" postings in different cities aren't merged by mistake.

2. Its canonical apply link: the URL with tracking parameters (utm_*,
   ref, trackingId, ...) and fragments removed, so the same LinkedIn or
   Indeed posting reached through two differently-tagged links, or a
   posting whose title was edited but whose URL stayed the same, is one job.

DedupIndex keeps both kinds of key pointing at one record and merges
records that turn out to be the same job, keeping the user's own marks
(Applied?, Not Interested?, Notes) and the earliest Date Added.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime
from typing import Callable, Iterable, Optional
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

# --- normalization -----------------------------------------------------------

_COMPANY_SUFFIXES = {
    "pvt", "private", "ltd", "limited", "llp", "llc", "inc", "incorporated",
    "corp", "corporation", "co", "company", "plc", "gmbh", "pte", "opc",
}
# Words that only say where the company is registered, e.g. "Info Edge (India) Ltd".
_COMPANY_TRAILING_NOISE = {"india", "the"}

UNKNOWN_COMPANY_VALUES = {"", "unknown", "n/a", "na", "none", "not disclosed", "confidential", "nan"}

_TITLE_ABBREVIATIONS = {
    "sr": "senior",
    "snr": "senior",
    "jr": "junior",
    "jnr": "junior",
    "dev": "developer",
    "engg": "engineer",
    "eng": "engineer",
    "mgr": "manager",
    "asst": "assistant",
    "assoc": "associate",
    "&": "and",
}
# Phrases portals bolt onto titles that don't change which job it is.
_TITLE_NOISE_PHRASES = [
    "urgent hiring", "urgently hiring", "urgent requirement", "urgent opening",
    "immediate joiners", "immediate joiner", "immediate joining", "immediate",
    "hiring now", "we are hiring", "hiring", "urgent",
    "work from home", "wfh", "remote", "hybrid", "onsite", "on site", "wfo",
    "full time", "fulltime", "permanent",
]
_NOISE_PATTERN = re.compile(r"\b(?:" + "|".join(re.escape(p) for p in _TITLE_NOISE_PHRASES) + r")\b")


def _ascii_fold(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")


def _tokens(text: str) -> list[str]:
    text = _ascii_fold(str(text or "")).lower().replace("&", " and ")
    # keep + and # so "C++" / "C#" / ".NET" stay distinct from "C"
    return re.findall(r"[a-z0-9+#]+", text.replace(".net", " dotnet "))


def is_unknown_company(company: str) -> bool:
    return _ascii_fold(str(company or "")).strip().lower() in UNKNOWN_COMPANY_VALUES


def normalize_company(company: str) -> str:
    if is_unknown_company(company):
        return ""
    words = _tokens(company)
    while words and words[-1] in _COMPANY_SUFFIXES | _COMPANY_TRAILING_NOISE:
        words.pop()
    while words and words[0] == "the":
        words.pop(0)
    # strip suffixes in the middle too ("Acme Pvt Ltd India") but never empty it
    core = [w for w in words if w not in _COMPANY_SUFFIXES]
    return " ".join(core or words)


def normalize_title(title: str) -> str:
    text = _ascii_fold(str(title or "")).lower()
    text = _NOISE_PATTERN.sub(" ", text)
    words = [_TITLE_ABBREVIATIONS.get(w, w) for w in _tokens(text)]
    return " ".join(words)


def normalize_location(location: str) -> str:
    """First city-like part of a location, with common alternate names unified."""
    first = str(location or "").split(",")[0]
    words = _tokens(first)
    joined = " ".join(words)
    return CITY_ALIASES.get(joined, joined)


# Different spellings/old names of the same place. Used for job identity and
# (via location_terms) for matching a profile's locations against listings.
CITY_ALIAS_GROUPS: list[set[str]] = [
    {"gurugram", "gurgaon"},
    {"bengaluru", "bangalore"},
    {"mumbai", "bombay", "navi mumbai"},
    {"chennai", "madras"},
    {"kolkata", "calcutta"},
    {"pune", "poona"},
    {"delhi", "new delhi", "delhi ncr", "ncr", "greater delhi area"},
    {"noida", "greater noida"},
    {"thiruvananthapuram", "trivandrum"},
    {"kochi", "cochin"},
    {"vadodara", "baroda"},
    {"mysuru", "mysore"},
]
CITY_ALIASES: dict[str, str] = {}
for _group in CITY_ALIAS_GROUPS:
    _canonical = sorted(_group)[0]
    for _name in _group:
        CITY_ALIASES[_name] = _canonical


def location_terms(location: str) -> list[str]:
    """A profile location plus its alternate spellings, e.g. 'Gurugram' ->
    ['Gurugram', 'gurgaon', 'gurugram']."""
    terms = [location]
    key = " ".join(_tokens(location))
    for group in CITY_ALIAS_GROUPS:
        if key in group:
            terms.extend(sorted(group))
    return list(dict.fromkeys(terms))


# --- canonical apply links ---------------------------------------------------

_TRACKING_PARAMS = {
    "ref", "refid", "ref_id", "referer", "referrer", "src", "source", "from",
    "trk", "trackingid", "tracking_id", "trkinfo", "lipi",
    "gclid", "fbclid", "msclkid", "mc_cid", "mc_eid", "_ga", "igshid",
    "position", "pagenum", "page", "searchid", "search_id", "sortby", "xid",
    "campaign", "medium", "origin", "vjk", "tk", "from_page", "currentjobid",
}
_TRACKING_PREFIXES = ("utm_", "pk_", "hsa_", "mkt_")


def canonical_url(url: str) -> str:
    """Strip tracking parameters/fragments so differently-tagged links to the
    same posting compare equal. Returns "" for an empty/unusable link."""
    url = str(url or "").strip()
    if not url or url.lower() in ("nan", "none"):
        return ""
    if "://" not in url:
        url = "https://" + url.lstrip("/")
    try:
        parts = urlsplit(url)
    except ValueError:
        return url.lower()
    host = (parts.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    if host.startswith("m."):
        host = host[2:]
    path = re.sub(r"/{2,}", "/", parts.path or "/").rstrip("/") or "/"
    query = parse_qsl(parts.query, keep_blank_values=False)

    # LinkedIn: /jobs/view/<slug>-<id> and ?currentJobId=<id> are the same job.
    if host.endswith("linkedin.com"):
        job_id = None
        m = re.search(r"/jobs/view/(?:[^/]*?-)?(\d{6,})", path)
        if m:
            job_id = m.group(1)
        else:
            for k, v in query:
                if k.lower() == "currentjobid" and v.isdigit():
                    job_id = v
        if job_id:
            return f"linkedin.com/jobs/view/{job_id}"
    # Indeed: the jk parameter is the job; everything else is tracking.
    if "indeed." in host:
        for k, v in query:
            if k.lower() == "jk" and v:
                return f"{host}/viewjob?jk={v.lower()}"

    kept = sorted(
        (k, v) for k, v in query
        if k.lower() not in _TRACKING_PARAMS and not k.lower().startswith(_TRACKING_PREFIXES)
    )
    return urlunsplit(("", host, path, urlencode(kept), "")).lstrip("/")


# --- identity ----------------------------------------------------------------

def fingerprint(company: str, title: str, location: str = "") -> str:
    """Name-based identity of a job (see module docstring)."""
    comp = normalize_company(company)
    ttl = normalize_title(title)
    if not ttl:
        return ""
    if comp:
        return f"{comp}|{ttl}"
    return f"?|{ttl}|{normalize_location(location)}"


_LISTING_PAGE_PATTERN = re.compile(
    r"(search|-jobs(-in-[^/]*)?$|/jobs?$|/jobs?/[^/]*-jobs[^/]*$|/(internships|careers|openings)$)"
)


def looks_like_listing_page(url: str) -> bool:
    """True for a search/results page rather than one job's page. Several
    scrapers fall back to the search page's URL when a card has no link of
    its own, so such a URL says nothing about which job a row is."""
    if not url:
        return False
    path = url.split("?", 1)[0].lower()
    path = path.split("/", 1)[1] if "/" in path else ""
    return path in ("", "/") or bool(_LISTING_PAGE_PATTERN.search("/" + path.strip("/")))


def identity_keys(
    company: str, title: str, location: str = "", link: str = "", skip_urls: frozenset = frozenset()
) -> list[str]:
    keys = []
    fp = fingerprint(company, title, location)
    if fp:
        keys.append("fp:" + fp)
    url = canonical_url(link)
    if url and url not in skip_urls and not looks_like_listing_page(url):
        keys.append("url:" + url)
    return keys


def row_identity_keys(row: dict, skip_urls: frozenset = frozenset()) -> list[str]:
    return identity_keys(
        str(row.get("Company") or ""),
        str(row.get("Job Title") or ""),
        str(row.get("Location") or ""),
        str(row.get("Apply Link") or ""),
        skip_urls,
    )


def shared_links(items: Iterable[tuple[str, str]]) -> frozenset:
    """Canonical links used by more than one different job (by fingerprint)
    in the same set of rows — e.g. a portal page whose cards all point to the
    same URL. Such a link must not be used to call rows the same job.
    items: (fingerprint, link) pairs."""
    seen: dict[str, set[str]] = {}
    for fp, link in items:
        url = canonical_url(link)
        if url and fp:
            seen.setdefault(url, set()).add(fp)
    return frozenset(url for url, fps in seen.items() if len(fps) > 1)


class DedupIndex:
    """
    Holds one record per real job. add() returns the record id the item
    ended up in; if the item matches an existing record by fingerprint OR
    link, `merge(existing, new)` decides the combined record. An item can
    match two different existing records (fingerprint matches one, link the
    other) — those two are then merged into one as well.
    """

    def __init__(self, keys_fn: Callable[[object], list[str]], merge: Callable[[object, object], object]):
        self._keys_fn = keys_fn
        self._merge = merge
        self._records: dict[int, object] = {}
        self._key_to_id: dict[str, int] = {}
        self._order: list[int] = []
        self._next_id = 0
        self.merged_count = 0

    def add(self, item) -> int:
        keys = [k for k in self._keys_fn(item) if k]
        hits = []
        for k in keys:
            rid = self._key_to_id.get(k)
            if rid is not None and rid not in hits:
                hits.append(rid)
        if not hits:
            rid = self._next_id
            self._next_id += 1
            self._records[rid] = item
            self._order.append(rid)
            for k in keys:
                self._key_to_id[k] = rid
            return rid

        target = hits[0]
        merged = self._records[target]
        for other in hits[1:]:
            merged = self._merge(merged, self._records.pop(other))
            self._order.remove(other)
            self.merged_count += 1
            for k, v in list(self._key_to_id.items()):
                if v == other:
                    self._key_to_id[k] = target
        merged = self._merge(merged, item)
        self.merged_count += 1
        self._records[target] = merged
        for k in list(keys) + [k for k in self._keys_fn(merged) if k]:
            self._key_to_id[k] = target
        return target

    def find(self, item) -> Optional[int]:
        for k in self._keys_fn(item):
            rid = self._key_to_id.get(k)
            if rid is not None:
                return rid
        return None

    def get(self, rid: int):
        return self._records[rid]

    def ids(self) -> list[int]:
        return list(self._order)

    def values(self) -> list:
        return [self._records[r] for r in self._order]

    def __len__(self) -> int:
        return len(self._order)


def unique_by_identity(items: Iterable, keys_fn: Callable[[object], list[str]]) -> list:
    """Keep the first of each set of items that share any identity key."""
    index = DedupIndex(keys_fn, merge=lambda a, b: a)
    for item in items:
        index.add(item)
    return index.values()


def parse_sheet_date(value) -> Optional[datetime]:
    """Dates in the sheet are written as dd-mm-YYYY text, but Excel turns
    them into real dates (or swaps day/month in US locale) if the user edits
    or re-saves the file. Accept all of those."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value
    text = str(value).strip()
    for fmt in ("%d-%m-%Y", "%d-%m-%Y %H:%M", "%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y", "%d.%m.%Y"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None
