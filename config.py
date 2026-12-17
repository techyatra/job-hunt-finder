"""
Generic settings. Nothing here is specific to any one person — edit
input/search_profile.txt and drop a resume in input/ to point the tool at
*your* search instead.
"""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent
OUTPUT_DIR = REPO_ROOT / "output"
LOGS_DIR = REPO_ROOT / "logs"

# One persistent file, created on first run and merged into on every run after
# that — new jobs get appended, existing jobs keep their Date Added/Applied?
# values, nothing is overwritten. This is NOT timestamped on purpose.
OUTPUT_FILE = OUTPUT_DIR / "Job_Matches.xlsx"

# Where the run-frequency check stores the last run's timestamp.
LAST_RUN_FILE = LOGS_DIR / "last_run.txt"

IST_TIMEZONE = "Asia/Kolkata"

# How far back (hours) to look for "recently posted" jobs where the source supports it.
HOURS_LOOKBACK = 72

# On the very first run (no output file yet), look back this many days so the
# tracker starts with a reasonable set of jobs instead of just today's.
FIRST_RUN_LOOKBACK_DAYS = 7

# On every later run, only keep jobs posted within this many hours — the idea
# is you run it roughly daily and only want what's newly posted since last time.
SUBSEQUENT_RUN_LOOKBACK_HOURS = 24

# Jobs with no detectable posted date are kept either way (lots of sources don't
# reliably report one) — this window only filters jobs that DO have a date.

# Warn (not block) if you run this again sooner than this many hours after your
# last run — most sources use the same lookback window, so you'd mostly just
# re-find what's already in your Excel file.
MIN_HOURS_BETWEEN_RUNS = 20

# Un-applied rows not found by any run for this many days (by Last Seen, or
# Date Added for rows from older versions of the file) are dropped on the
# next run, so the tracker doesn't grow forever with postings that have
# expired or you decided to skip. Applied rows (Applied? = Y) are never dropped.
MAX_TRACKED_AGE_DAYS = 30

# Before each save, the previous Job_Matches.xlsx is copied to
# output/backups/. This many of those copies are kept.
BACKUPS_TO_KEEP = 5

# If Job_Matches.xlsx is open in Excel when a run finishes, wait and retry
# this many times before saving the results to a separate
# Job_Matches.pending-<time>.xlsx file (merged back in on the next run).
FILE_LOCK_RETRIES = 3
FILE_LOCK_RETRY_SECONDS = 10

# How many years above the candidate's own experience a job can require before
# it's filtered out (keeps obviously-senior roles out, but isn't too strict).
EXPERIENCE_TOLERANCE_YEARS = 2

# A candidate at or below this many years of experience is treated as a
# fresher/junior search — a "Senior ..." title is excluded outright for them
# (see title_signals_senior in job_utils.py), regardless of whether an
# explicit years-required number could be parsed out of the description.
FRESHER_EXPERIENCE_THRESHOLD_YEARS = 1

# NOTE: this used to be tighter (1) than EXPERIENCE_TOLERANCE_YEARS, on the
# reasoning that a fresher shouldn't match a "2-5 years" posting. In practice
# that caused real jobs to be wrongly rejected at scale (observed: Shine
# 6/18 kept -> 0/18, LinkedIn 3/36 -> 0/60, Indeed 2/11 -> 0/3, after this
# went into effect) — years-required numbers mined from free text are often
# false positives (a company's "10+ years in the industry", a stray salary
# figure, etc., not an actual requirement), and a tight fresher-specific
# tolerance turns every one of those false positives into a wrongful
# rejection. Kept equal to EXPERIENCE_TOLERANCE_YEARS until the text-mining
# itself is more precise; title_signals_senior() is the more reliable
# fresher-specific signal and still applies regardless of this value.
FRESHER_EXPERIENCE_TOLERANCE_YEARS = EXPERIENCE_TOLERANCE_YEARS

# Cap on role x location search combinations per source, to keep run time sane.
MAX_SEARCH_COMBOS_PER_SOURCE = 6

# Naukri pages through all matching results for a query; without a cap, a
# broad single-word search term (e.g. just "Java") can return hundreds of
# pages per location and make a run take hours. This caps it per (term,
# location) combo — the jobs most likely to be relevant are on the first
# few pages anyway (Naukri sorts by freshness/relevance).
MAX_NAUKRI_PAGES_PER_QUERY = 3

MAX_RETRIES = 3
RETRY_DELAY_SECONDS = 5

HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-IN,en;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

# --- Turn sources on/off ---
SOURCES_TO_RUN = {
    "jobspy": True,          # LinkedIn, Indeed, Glassdoor, Google (via python-jobspy)
    "naukri": True,
    "instahyre": True,
    "cutshort": True,
    "foundit": True,
    "shine": True,
    "freshersworld": True,
    "remotive": True,        # remote-job API (global, filters on role keywords)
    "themuse": True,         # remote/global entry-level-friendly API
    # Newer additions — unverified against the live sites (see each
    # scrapers/<name>.py module docstring for confidence level). Turn any
    # of these off here if it's consistently returning 0 for you and you'd
    # rather skip the wasted request time.
    "internshala": True,
    "wellfound": True,
    "workindia": True,
    "apna": True,
    "unstop": True,
    "hirect": True,
}

# jobspy-specific. Google and Glassdoor are supported but off by default — in
# practice they return fewer/staler India results than LinkedIn+Indeed (per
# python-jobspy's own known limitations). Add "google" and/or "glassdoor" here
# to turn them on; no separate toggle needed, this list is the toggle.
JOBSPY_SITES = ["linkedin", "indeed", "glassdoor"]
JOBSPY_RESULTS_WANTED = 40
JOBSPY_COUNTRY_INDEED = "India"

# --- Output sheets ---
PLATFORM_SHEET_NAMES = {
    "jobspy_linkedin": "LinkedIn",
    "jobspy_indeed": "Indeed",
    "jobspy_glassdoor": "Glassdoor",
    "jobspy_google": "Google_Jobs",
    "naukri": "Naukri",
    "instahyre": "Instahyre",
    "cutshort": "Cutshort",
    "foundit": "Foundit",
    "shine": "Shine",
    "freshersworld": "Freshersworld",
    "remotive": "Remote_Jobs",
    "themuse": "Remote_Jobs",
}

ALL_JOBS_SHEET = "All_Jobs"
TOP_MATCHES_SHEET = "Top_Matches"
SUMMARY_SHEET = "Run_Summary"

TOP_MATCHES_SIZE = 25
TOP_MATCHES_MIN_SCORE = 30

SHEET_COLUMNS = [
    "Job Title",
    "Company",
    "Location",
    "Salary (if shown)",
    "Posted Date",
    "Date Added",
    "Last Seen",
    "Apply Link",
    "Skills Matched",
    "Match %",
    "Source",
    "Applied?",
    "Not Interested?",
    "Caution Flags",
    "Notes",
]

# Phrases in a job's title/description that commonly indicate a spammy or
# fake posting — flagged for you to double-check, never auto-filtered out,
# since this is a heuristic and can misfire.
SPAM_SIGNAL_PHRASES = [
    "registration fee",
    "processing fee",
    "security deposit",
    "refundable deposit",
    "pay to apply",
    "nominal fee",
    "training fee",
    "no interview",
    "instant offer",
    "offer letter without interview",
    "whatsapp only",
    "telegram only",
    "contact on whatsapp",
    "reputed mnc",
    "reputed company",
    "leading company",
    "top mnc",
]

# Run_Summary is an append-only log (one block of rows per run), not overwritten.
SUMMARY_COLUMNS = ["Run Date/Time", "Source", "Jobs Found (raw)", "New Jobs Added", "Total In Sheet", "Status"]
