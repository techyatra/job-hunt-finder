from dedup import (
    DedupIndex,
    canonical_url,
    fingerprint,
    identity_keys,
    location_terms,
    normalize_company,
    normalize_title,
)


def test_company_legal_suffixes_and_punctuation_are_ignored():
    names = ["Infosys Ltd", "Infosys Limited", "INFOSYS LTD.", "Infosys Pvt. Ltd", "Infosys (India) Private Limited"]
    assert {normalize_company(n) for n in names} == {"infosys"}


def test_different_companies_stay_different():
    assert fingerprint("Infosys", "Java Developer") != fingerprint("Wipro", "Java Developer")


def test_title_abbreviations_noise_and_punctuation():
    a = fingerprint("TCS", "Sr. Java Developer - Urgent Hiring")
    b = fingerprint("TCS", "Senior Java Developer")
    c = fingerprint("TCS", "Senior Java Developer (Remote)")
    d = fingerprint("TCS", "senior  java   developer")
    assert a == b == c == d


def test_language_names_with_symbols_are_not_merged():
    titles = ["C Developer", "C++ Developer", "C# Developer", ".NET Developer"]
    assert len({normalize_title(t) for t in titles}) == 4


def test_unknown_company_uses_location_so_different_jobs_are_not_merged():
    noida = fingerprint("Unknown", "Java Developer", "Noida, UP")
    pune = fingerprint("", "Java Developer", "Pune")
    assert noida != pune
    assert noida == fingerprint("unknown", "Java Developer", "Noida")


def test_city_alternate_names_count_as_one_place():
    assert fingerprint("", "Java Developer", "Gurgaon") == fingerprint("", "Java Developer", "Gurugram, Haryana")
    assert "gurgaon" in location_terms("Gurugram")


def test_canonical_url_drops_tracking_parameters():
    a = canonical_url("https://www.naukri.com/job-listings-java-dev-123?src=jobsearchDesk&xp=1&px=1&utm_source=x#apply")
    b = canonical_url("http://naukri.com/job-listings-java-dev-123/?xp=1&px=1")
    assert a == b


def test_canonical_url_linkedin_forms_match():
    a = canonical_url("https://www.linkedin.com/jobs/view/java-developer-at-acme-4499552232?refId=abc&trackingId=xyz")
    b = canonical_url("https://in.linkedin.com/jobs/view/4499552232/")
    c = canonical_url("https://www.linkedin.com/jobs/search/?currentJobId=4499552232&keywords=java")
    assert a == b == c == "linkedin.com/jobs/view/4499552232"


def test_canonical_url_indeed_keeps_only_job_key():
    a = canonical_url("https://in.indeed.com/viewjob?jk=DD52E9FFA362&from=serp&vjs=3")
    b = canonical_url("https://in.indeed.com/viewjob?vjs=3&jk=dd52e9ffa362")
    assert a == b


def test_canonical_url_handles_empty_and_nan():
    assert canonical_url("") == ""
    assert canonical_url("nan") == ""
    assert canonical_url(None) == ""


def test_index_merges_by_link_when_title_changed():
    rows = [
        {"c": "Acme", "t": "Java Developer", "l": "https://x.com/j/1?utm_source=a"},
        {"c": "Acme", "t": "Java Developer (Spring Boot)", "l": "https://x.com/j/1"},
    ]
    index = DedupIndex(lambda r: identity_keys(r["c"], r["t"], "", r["l"]), merge=lambda a, b: b)
    for r in rows:
        index.add(r)
    assert len(index) == 1


def test_index_bridges_two_records_that_turn_out_to_be_one_job():
    # A and B look unrelated until C shares A's name and B's link.
    a = {"c": "Acme", "t": "Java Developer", "l": "https://x.com/j/1"}
    b = {"c": "Acme Corp", "t": "Backend Engineer", "l": "https://x.com/j/2"}
    c = {"c": "Acme", "t": "Java Developer", "l": "https://x.com/j/2"}
    index = DedupIndex(lambda r: identity_keys(r["c"], r["t"], "", r["l"]), merge=lambda x, y: y)
    for r in (a, b, c):
        index.add(r)
    assert len(index) == 1
    assert index.merged_count == 2


def test_search_page_links_never_make_two_jobs_one():
    from dedup import looks_like_listing_page

    for url in ["https://www.shine.com/job-search/java-jobs-in-noida", "https://www.naukri.com/java-jobs-in-noida",
                "https://internshala.com/jobs/java-jobs", "https://apna.co/jobs?search=java", "https://hirect.in/"]:
        assert looks_like_listing_page(canonical_url(url)), url
    for url in ["https://www.shine.com/jobs/java-backend-developer-ii/acme/12345",
                "https://www.naukri.com/job-listings-java-developer-acme-noida-1-3-years-171224000123",
                "https://linkedin.com/jobs/view/4499552232"]:
        assert not looks_like_listing_page(canonical_url(url)), url
