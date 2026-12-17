"""run.py end to end, with fake portals instead of the internet."""

from __future__ import annotations

import pytest
from openpyxl import load_workbook

import config
import run as run_module
import scrapers
from job_utils import JobRecord, now_ist
from profile import Profile


@pytest.fixture
def fake_portals(monkeypatch):
    profile = Profile(roles=["Java Developer"], locations=["Noida"], skills=["Java"], experience_years=0)
    monkeypatch.setattr(run_module.profile_module, "load_profile", lambda: profile)
    monkeypatch.setattr(config, "SOURCES_TO_RUN", {k: False for k in config.SOURCES_TO_RUN})

    def enable(key, fn):
        config.SOURCES_TO_RUN[key] = True
        monkeypatch.setattr(scrapers, f"scrape_{key}", fn)

    return enable


def job(title, company, link):
    return JobRecord(title=title, company=company, location="Noida", apply_link=link,
                     description="Java", posted_date=now_ist())


def _titles(sheet):
    ws = load_workbook(config.OUTPUT_FILE)[sheet]
    return [r[0] for r in ws.iter_rows(min_row=2, values_only=True) if any(r)]


def test_duplicates_within_one_source_are_dropped(fake_portals):
    fake_portals("naukri", lambda p: [
        job("Java Developer", "Acme Pvt Ltd", "https://naukri.com/j/1?src=a"),
        job("Java Developer", "Acme Private Limited", "https://naukri.com/j/1?src=b"),
    ])
    assert run_module.main() == 0
    assert _titles("Naukri") == ["Java Developer"]


def test_ctrl_c_mid_run_still_saves_what_was_found(fake_portals):
    fake_portals("naukri", lambda p: [job("Java Developer", "Acme", "https://naukri.com/j/1")])

    def interrupted(p):
        raise KeyboardInterrupt

    fake_portals("shine", interrupted)
    assert run_module.main() == 0
    assert _titles("All_Jobs") == ["Java Developer"]
    assert not config.LAST_RUN_FILE.exists()  # an interrupted run doesn't count as a full run


def test_failed_and_empty_portals_are_marked_in_run_summary(fake_portals):
    fake_portals("naukri", lambda p: [])

    def boom(p):
        raise RuntimeError("HTTP 403")

    fake_portals("foundit", boom)
    run_module.main()
    ws = load_workbook(config.OUTPUT_FILE)["Run_Summary"]
    status = {r[1]: r[5] for r in ws.iter_rows(min_row=2, values_only=True)}
    assert status == {"Naukri": "empty", "Foundit": "failed"}


def test_lookback_covers_the_days_since_the_last_run():
    from datetime import timedelta

    config.LOGS_DIR.mkdir(parents=True, exist_ok=True)
    assert run_module._lookback_hours(is_first_run=True) == config.FIRST_RUN_LOOKBACK_DAYS * 24
    assert run_module._lookback_hours(is_first_run=False) == config.FIRST_RUN_LOOKBACK_DAYS * 24  # no record yet

    config.LAST_RUN_FILE.write_text((now_ist() - timedelta(hours=2)).isoformat())
    assert run_module._lookback_hours(False) == config.SUBSEQUENT_RUN_LOOKBACK_HOURS

    config.LAST_RUN_FILE.write_text((now_ist() - timedelta(days=4)).isoformat())
    assert run_module._lookback_hours(False) == 4 * 24 + run_module.LOOKBACK_OVERLAP_HOURS

    config.LAST_RUN_FILE.write_text((now_ist() - timedelta(days=40)).isoformat())
    assert run_module._lookback_hours(False) == config.FIRST_RUN_LOOKBACK_DAYS * 24

    config.LAST_RUN_FILE.write_text("garbage")
    assert run_module._lookback_hours(False) == config.FIRST_RUN_LOOKBACK_DAYS * 24
