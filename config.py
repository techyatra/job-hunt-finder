"""
Generic settings. Nothing here is specific to any one person — edit
input/search_profile.txt and drop a resume in input/ to point the tool at
*your* search instead.
"""

from __future__ import annotations

import os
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
HOURS_LOOKBACK = 7 * 24

# On the very first run (no output file yet), look back this many days so the
# tracker starts with a reasonable set of jobs instead of just today's.
FIRST_RUN_LOOKBACK_DAYS = 7

# On every later run, keep jobs posted within this many hours. A seven-day
# window accommodates delayed portal timestamps or less-frequent runs, while
# deduplication still prevents repeats.
SUBSEQUENT_RUN_LOOKBACK_HOURS = 7 * 24

# Jobs with no detectable posted date are kept either way (lots of sources don't
# reliably report one) — this window only filters jobs that DO have a date.

# Warn (not block) if you run this again sooner than this many hours after your
# last run — most sources use the same lookback window, so you'd mostly just
# re-find what's already in your Excel file.
MIN_HOURS_BETWEEN_RUNS = 20

# Un-applied rows older than this (by Date Added) are dropped on the next run,
# so the tracker doesn't grow forever with postings you decided to skip.
# Applied rows (Applied? = Y) are never dropped.
MAX_TRACKED_AGE_DAYS = 30

# How many years above the candidate's own experience a job can require before
# it's filtered out (keeps obviously-senior roles out, but isn't too strict).
EXPERIENCE_TOLERANCE_YEARS = 2

# Cap on role x location search combinations per source, to keep run time sane.
MAX_SEARCH_COMBOS_PER_SOURCE = 6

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
}

# jobspy-specific. Google and Glassdoor are supported but off by default — in
# practice they return fewer/staler India results than LinkedIn+Indeed (per
# python-jobspy's own known limitations). Add "google" and/or "glassdoor" here
# to turn them on; no separate toggle needed, this list is the toggle.
JOBSPY_SITES = ["linkedin", "indeed"]
JOBSPY_RESULTS_WANTED = 40
JOBSPY_COUNTRY_INDEED = "India"

# Optional Google Sheets mirror. Set JOB_HUNT_GOOGLE_SHEET_ID and provide a
# service-account JSON file shared with the target Google Sheet before enabling.
GOOGLE_SHEETS_ENABLED = os.getenv("JOB_HUNT_GOOGLE_SHEETS_ENABLED", "").strip().lower() in {
    "1", "true", "yes", "on"
}
GOOGLE_SHEET_ID = os.getenv("JOB_HUNT_GOOGLE_SHEET_ID", "").strip()
GOOGLE_CREDENTIALS_FILE = Path(
    os.getenv("JOB_HUNT_GOOGLE_CREDENTIALS_FILE", str(REPO_ROOT / "input" / "google_service_account.json"))
)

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

# Safe assisted-application rules. These rules only create a review queue; the
# final application submission must still be confirmed by the user.
ASSISTED_APPLY_SOURCES = {"Naukri", "Instahyre"}
ASSISTED_APPLY_MIN_MATCH_PCT = 50  # strictly greater than this value

SHEET_COLUMNS = [
    "Job Title",
    "Company",
    "Location",
    "Salary (if shown)",
    "Posted Date",
    "Date Added",
    "Apply Link",
    "Skills Matched",
    "Match %",
    "Source",
    "Apply Eligibility",
    "Applied?",
    "Notes",
]

# Run_Summary is an append-only log (one block of rows per run), not overwritten.
SUMMARY_COLUMNS = [
    "Run Date/Time",
    "Source",
    "Jobs Found (raw)",
    "Relevant Jobs Kept",
    "New Jobs Added",
    "Total In Sheet",
]
