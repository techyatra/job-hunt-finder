from datetime import timedelta

from job_utils import (
    JobRecord,
    dedupe_jobs,
    exceeds_experience_budget,
    format_salary,
    location_matches,
    now_ist,
    parse_relative_posted,
)
from profile import Profile


def test_format_salary_never_shows_nan_or_float_noise():
    nan = float("nan")
    assert format_salary(nan, nan, "INR") == ""
    assert format_salary(None, None) == ""
    assert format_salary(0, 0, "INR") == ""
    assert format_salary(12000.0, 40000.0, "INR") == "12000-40000 INR"
    assert format_salary(None, 500000, "INR") == "500000 INR"
    assert format_salary(3, 6, suffix="LPA") == "3-6 LPA"
    assert format_salary(5.5, nan, "nan") == "5.5"


def test_parse_relative_posted_yesterday_and_iso():
    now = now_ist()
    assert abs((now - parse_relative_posted("Posted yesterday")) - timedelta(days=1)) < timedelta(minutes=1)
    iso = parse_relative_posted("2026-12-17T05:00:00Z")
    assert iso is not None and iso.hour == 10 and iso.minute == 30  # IST
    assert parse_relative_posted("30+ days ago") is not None
    assert parse_relative_posted("") is None


def test_sr_dot_title_counts_as_senior_for_a_fresher():
    fresher = Profile(roles=["Java Developer"], experience_years=0)
    job = JobRecord(title="Sr. PHP Developer", company="X", location="Delhi")
    assert exceeds_experience_budget(job, fresher)


def test_location_alternate_names_match_but_not_inside_other_words():
    profile = Profile(roles=["Java Developer"], locations=["Gurugram", "Delhi"])
    assert location_matches(JobRecord(title="t", company="c", location="Gurgaon, Haryana"), profile)
    assert location_matches(JobRecord(title="t", company="c", location="Delhi NCR"), profile)
    # "ncr" is a Delhi alias; it must not match inside "increase"
    job = JobRecord(title="t", company="c", location="Pune", description="increase revenue")
    assert not location_matches(job, profile)


def test_dedupe_jobs_uses_normalized_names_and_links():
    jobs = [
        JobRecord(title="Java Developer", company="Acme Pvt Ltd", location="Noida", apply_link="https://a.com/1?utm_source=x"),
        JobRecord(title="Java Developer", company="Acme Private Limited", location="Noida"),
        JobRecord(title="Java Dev (Urgent)", company="ACME", location="Noida"),
        JobRecord(title="Spring Boot Engineer", company="Other", location="Noida", apply_link="https://a.com/1"),
        JobRecord(title="Java Developer", company="Beta", location="Noida"),
    ]
    out = dedupe_jobs(jobs)
    # The Spring Boot job shares Acme's link in the same batch, so that link is
    # treated as a fallback link and doesn't make them one job.
    assert [j.company for j in out] == ["Acme Pvt Ltd", "Other", "Beta"]


def test_dedupe_jobs_ignores_a_link_shared_by_different_jobs():
    shared = "https://portal.com/listing/1"
    jobs = [JobRecord(title="Java Developer", company="A", location="Noida", apply_link=shared),
            JobRecord(title="Go Developer", company="B", location="Noida", apply_link=shared)]
    assert len(dedupe_jobs(jobs)) == 2
