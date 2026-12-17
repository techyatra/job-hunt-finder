"""Shared test setup: run against the repo's modules (its profile.py, not the
standard library's) and keep every file a test writes inside a temp folder."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
# A stdlib "profile" module may already be imported by the test runner.
if "profile" in sys.modules and not hasattr(sys.modules["profile"], "Profile"):
    del sys.modules["profile"]

import config  # noqa: E402


@pytest.fixture(autouse=True)
def _fast_and_isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path / "output")
    monkeypatch.setattr(config, "OUTPUT_FILE", tmp_path / "output" / "Job_Matches.xlsx")
    monkeypatch.setattr(config, "LOGS_DIR", tmp_path / "logs")
    monkeypatch.setattr(config, "LAST_RUN_FILE", tmp_path / "logs" / "last_run.txt")
    monkeypatch.setattr(config, "FILE_LOCK_RETRY_SECONDS", 0)
    yield


@pytest.fixture
def out_file(tmp_path) -> Path:
    return tmp_path / "output" / "Job_Matches.xlsx"


def make_row(title: str, company: str, link: str = "", source: str = "LinkedIn", match: int = 60, **extra) -> dict:
    """A fresh row as run.py hands it to excel_writer (job_utils.job_to_row shape)."""
    row = {
        "Job Title": title,
        "Company": company,
        "Location": extra.pop("location", "Noida"),
        "Salary (if shown)": "",
        "Posted Date": "",
        "Apply Link": link,
        "Skills Matched": "Java",
        "Match %": match,
        "Source": source,
        "Caution Flags": "",
        "Notes": "",
    }
    row.update(extra)
    return row
