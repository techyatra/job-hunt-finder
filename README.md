# Job Hunt Finder

A generic job search tool. Give it **your resume** and **the roles you want**,
run one command, and it searches LinkedIn, Indeed, Naukri, Instahyre,
Cutshort, Foundit, Shine, Freshersworld, Remotive and The Muse, scores every
job against your skills/experience/roles/location, and writes an Excel file
ranking the best matches.

Not tied to any one profession or city — works for any role, any skill set,
any location you type in.

## Setup

```bash
pip install -r requirements.txt
playwright install chromium   # optional, only needed if a portal's API/HTML path is blocked
```

## 1. Add your resume

Drop a single resume file into `input/` as either:

- `input/resume.pdf`
- `input/resume.docx`

The tool reads it to auto-detect your skills (from a built-in catalog of
tech/business skills) and estimate your years of experience.

## 2. Tell it what you're looking for

```bash
cp input/search_profile.txt.example input/search_profile.txt
```

Edit `input/search_profile.txt`:

```
roles: Java Developer, Backend Engineer, Full Stack Developer
locations: Noida, Gurugram, Remote
skills:
experience_years:
```

- `roles` — comma-separated job titles to search for. Required.
- `locations` — comma-separated cities. Include `Remote` to also pull
  remote-friendly roles. Leave blank to search without a location filter.
- `skills` — optional. Leave blank to auto-detect from your resume.
- `experience_years` — optional. Leave blank to auto-estimate from your resume.

## 3. Run it

```bash
python run.py
```

Output lands in `output/Job_Matches_<timestamp>.xlsx` with:

- **Top_Matches** — best-scoring jobs across every source, start here
- **All_Jobs** — every matching job, deduplicated, ranked by Match %
- One sheet per source (LinkedIn, Naukri, Instahyre, …)
- **Run_Summary** — how many jobs each source returned vs. how many passed filtering

**Match %** combines: how many of your skills appear in the job description,
whether the role title matches what you're searching for, whether the
location matches, and how closely the stated experience requirement fits
your own.

## Turning sources on/off

Edit `SOURCES_TO_RUN` in `config.py`:

```python
SOURCES_TO_RUN = {
    "jobspy": True,       # LinkedIn, Indeed, Glassdoor, Google
    "naukri": True,
    "instahyre": True,
    "cutshort": True,
    "foundit": True,
    "shine": True,
    "freshersworld": True,
    "remotive": True,     # remote jobs, any country
    "themuse": True,      # remote/entry-level-friendly jobs
}
```

The Indian portal scrapers (Naukri, Instahyre, Cutshort, Foundit, Shine,
Freshersworld) are most useful if you're job-hunting in India; turn them off
if you're not. `jobspy`, `remotive` and `themuse` work for any country.

## Notes & limitations

- Portal scrapers depend on public pages/APIs that can change or rate-limit
  you. If a source returns 0 jobs, the run still completes — check the
  `Run_Summary` sheet and the `logs/` folder for what happened.
- Experience estimation from a resume is a heuristic (it looks for an
  explicit "X years of experience" line, or sums date ranges like "2021 –
  Present"). If it gets it wrong, just set `experience_years:` by hand in
  `input/search_profile.txt`.
- Your resume and `search_profile.txt` are listed in `.gitignore` — they
  won't be committed if you fork/push this repo.
