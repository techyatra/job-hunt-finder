# Job Hunt Finder

A generic job search tool. Give it **your resume** and **the roles you want**,
run one command, and it searches LinkedIn, Indeed, Naukri, Instahyre,
Cutshort, Foundit, Shine, Freshersworld, Remotive and The Muse, scores every
job against your skills/experience/roles/location, and writes an Excel file
ranking the best matches.

Not tied to any one profession or city — works for any role, any skill set,
any location you type in.

This README has two parts:

- **[Step-by-step local setup](#step-by-step-local-setup)** — do this once, from zero, even if you've never used Python or Git before.
- **[Using the tool](#using-the-tool)** — adding your resume, search profile, running it, reading the output.

---

## Step-by-step local setup

Do these steps in order, on your own computer (Windows, macOS, or Linux).
Everything below runs in a **terminal** — on Windows that's "Command Prompt"
or "PowerShell", on macOS it's "Terminal" (search for it in Spotlight), on
Linux it's whatever terminal app your distro ships with.

### Step 1 — Install Python

You need **Python 3.10 or newer**.

Check if you already have it:

```bash
python3 --version
```

(On Windows, try `python --version` if `python3` isn't recognized.)

If that prints `Python 3.10.x` or higher, skip to Step 2. Otherwise:

**Windows:**
1. Go to [python.org/downloads](https://www.python.org/downloads/) and download the latest Python 3 installer.
2. Run it. **Check the box that says "Add Python to PATH"** before clicking Install — this is the step people most often miss, and without it `python` won't work in the terminal.
3. Open a new Command Prompt and confirm: `python --version`.

**macOS:**
1. Install [Homebrew](https://brew.sh/) if you don't have it (one command from their site).
2. Run: `brew install python`
3. Confirm: `python3 --version`

**Linux (Debian/Ubuntu):**
```bash
sudo apt update
sudo apt install python3 python3-pip python3-venv
```

### Step 2 — Install Git

You need Git to clone (download) the repository.

Check if you have it:

```bash
git --version
```

If not:
- **Windows:** download from [git-scm.com/downloads](https://git-scm.com/downloads) and run the installer (defaults are fine).
- **macOS:** `brew install git`, or it may prompt you to install Xcode Command Line Tools the first time you run `git`.
- **Linux:** `sudo apt install git`

### Step 3 — Clone this repository

This downloads a copy of the project to your computer. Pick a folder you're
comfortable working in (e.g. your Documents folder), open a terminal there,
and run:

```bash
git clone https://github.com/techyatra/job-hunt-finder.git
```

> **Important:** type/paste the **whole line above, starting with the word
> `git clone`**. A very common mistake is pasting only the URL
> (`https://github.com/...`) without `git clone` in front of it — that
> fails with `'https:' is not recognized as an internal or external
> command`, the repository never actually gets downloaded, and every step
> after this one will then fail in confusing ways (e.g. `cd job-hunt-finder`
> saying the path doesn't exist, or `pip install` saying
> `requirements.txt` doesn't exist) because you're not inside the project
> folder. If you see either of those errors, you likely hit this — just
> run the full `git clone ...` command above first.

Then move into the folder it just created:

```bash
cd job-hunt-finder
```

You should now be inside the `job-hunt-finder` folder — everything below
assumes your terminal is in this folder.

### Step 4 — Run the setup script (recommended — does Steps 4a/4b for you)

This one script creates the virtual environment, installs every package,
and downloads the browser Naukri's fallback needs — the slow, fiddly part
of setup — in one go.

- **Windows:** double-click `setup.bat` in the `job-hunt-finder` folder (in
  File Explorer), or run it from Command Prompt:
  ```bash
  setup.bat
  ```
- **macOS/Linux:**
  ```bash
  ./setup.sh
  ```

It prints what it's doing at each step. If Python wasn't found, it tries to
install it for you automatically (via `winget` on Windows, `brew` on macOS,
`apt` on Linux) and tells you to close the window and run the script again
afterward — Windows needs a fresh terminal for the newly-installed `python`
command to be recognized. If none of those package managers are available,
it tells you to install Python manually (same as Step 1 above) and try again.

Once it finishes, skip to Step 6 below.

<details>
<summary>Manual setup (only if the script doesn't work for you)</summary>

#### Step 4a — Create a virtual environment

A virtual environment keeps this project's Python packages separate from
everything else on your computer, so they can't conflict with other
projects.

```bash
python3 -m venv .venv
```

Activate it (you need to do this **every time** you open a new terminal to
work on this project):

- **Windows (Command Prompt):** `.venv\Scripts\activate.bat`
- **Windows (PowerShell):** `.venv\Scripts\Activate.ps1`
- **macOS/Linux:** `source .venv/bin/activate`

Your terminal prompt should now show `(.venv)` at the start of the line.

#### Step 4b — Install the required packages

With your virtual environment activated:

```bash
pip install -r requirements.txt
playwright install chromium
```

(On some systems you may need `pip3` instead of `pip`.)

This installs: `python-jobspy` (LinkedIn/Indeed/Glassdoor/Google search),
`requests` + `beautifulsoup4` + `lxml` (for the portal scrapers),
`pandas` + `openpyxl` (for building the Excel file), `pypdf` +
`python-docx` (for reading your resume), and `playwright` + a headless
Chromium browser (used as Naukri's last-resort fallback — Naukri actively
blocks plain scraping requests, so a real rendered browser session gets
past that far more reliably).

If you hit a permissions error, do **not** use `sudo pip install` — make
sure the virtual environment above is activated, then re-run the command.

</details>

### Step 5 — (covered by Step 4 above)

### Step 6 — You're set up

Continue to [Using the tool](#using-the-tool) below.

Every time you come back to use the tool later, you only need to:

- **Windows:** double-click `run.bat`
- **macOS/Linux:** `./run.sh`

(or manually: activate the virtual environment, then `python run.py`, same
as before.)

---

## Using the tool

### 1. Add your resume

Drop your resume into the `input/` folder. It **must be named exactly**:

- `input/resume.pdf`, or
- `input/resume.docx`

Either format works equally well — a PDF exported from Word, a PDF from
Canva/LinkedIn, a `.docx` file, it doesn't matter, as long as the filename
is exactly `resume.pdf` or `resume.docx` (lowercase, no version numbers or
extra words). The tool looks for that exact filename to find your resume —
if you name it `Umang_Resume_Final_v2.pdf`, it will **not** be found, and
you'll see a warning printed when you run the tool.

If you have multiple resume versions, pick the one you want this run to use
and copy/rename it to `input/resume.pdf` (or `.docx`).

The tool reads this file to auto-detect:
- your **skills** (matched against a built-in catalog of ~150 common tech/business skills), and
- your **years of experience** (from an explicit "X years of experience" line, or by summing employment date ranges like "Jan 2023 – Present").

You can skip the resume entirely and type your skills/experience manually
instead — see step 2.

### 2. Tell it what you're looking for

Copy the example profile file:

```bash
cp input/search_profile.txt.example input/search_profile.txt
```

Open `input/search_profile.txt` in any text editor and fill it in:

```
roles: Java Developer, Backend Engineer, Full Stack Developer
locations: Noida, Gurugram, Remote
skills:
experience_years:
```

| Field | Required? | What it does |
|---|---|---|
| `roles` | **Yes** | Comma-separated job titles to search for. A job must match at least one of these (in its title or description) to be kept. |
| `locations` | No | Comma-separated cities. Include `Remote` to also pull remote-friendly roles. Leave blank to search without a location filter (will return jobs from anywhere). |
| `skills` | No | Comma-separated skills, e.g. `Java, Spring Boot, MySQL`. Leave blank to auto-detect from your resume. If you type anything here, it **overrides** auto-detection entirely. |
| `experience_years` | No | A number, e.g. `2` or `1.5`. Leave blank to auto-estimate from your resume. If you type a number here, it **overrides** auto-detection entirely. |

You do **not** need both a resume and manually-typed skills/experience —
either one alone is enough. Use both if you want manual values to take
priority over what the resume parser detects.

### 3. Run it

- **Windows:** double-click `run.bat`, or run it from Command Prompt
- **macOS/Linux:** `./run.sh`
- Or manually, with the virtual environment activated: `python run.py`

You'll see progress printed to the terminal as each source is searched
(this can take a few minutes — it's making real web requests, with polite
delays between them so sites don't block it). When it finishes, it prints
the output file path.

### 4. Read the output

Output is **one persistent file**: `output/Job_Matches.xlsx`. The first run
creates it; every run after that **merges into the same file** — it doesn't
create a new timestamped file each time. New jobs get added, jobs you've
already seen stay as they were, and nothing is ever silently overwritten.

It has these sheets:

- **Top_Matches** — the best-scoring jobs across every source. Start here.
- **All_Jobs** — every matching job, once each, ranked by Match %. A job listed on several portals is one row here, and its **Source** column names every portal it was found on.
- One sheet per source it searched (LinkedIn, Naukri, Instahyre, …).
- **Run_Summary** — an append-only log: every run adds a new block of rows (one per source) showing jobs found raw, genuinely new jobs added, total now tracked, and a **Status**: `ok`, `empty` (the portal answered but gave nothing — usually it blocked the search or changed its page layout) or `failed` (an error; see `logs/`). Old runs' rows are never deleted, so you can see history. Check this if a sheet looks empty.

Each job row has:

- **Date Added** — the date *you* first found this job (set once, never changes on later runs, even if the posting's own "Posted Date" is older).
- **Last Seen** — the last run that found this job still listed. A job whose Last Seen stops moving has probably expired or been filled.
- **Applied?** — blank by default. Type `Y` in this cell once you've applied (`Yes`, `Done`, `X` or ✓ work too). You can type it in **any** sheet — a source sheet, All_Jobs or Top_Matches — and the next run copies it to every sheet that job appears in. **This is preserved forever** — re-running the tool never clears it or removes that row's "applied" status, even if that portal stops listing the job.
- **Not Interested?** — blank by default. Type `Y` to hide a job from the **Top_Matches** sheet without deleting it — it stays visible in its source sheet and in All_Jobs, just out of the ranked view. Also preserved forever, same as Applied?.
- **Caution Flags** — automatically flags common spammy-posting phrases (a registration/processing fee, "no interview needed", WhatsApp/Telegram-only contact, a vague "reputed MNC" company name, etc.) so you can double-check before applying. This is a heuristic, not a verdict — it never filters a job out, it just flags it.
- **Match %** — combines: how many of your skills appear in the job description, whether the role title matches what you searched for, whether the location matches, and how closely the job's stated experience requirement fits your own.

A job already in your file that gets found again on a later run has its
*other* fields (Posted Date, Apply Link, Match %, Skills Matched, Caution
Flags) refreshed to the latest values — only Date Added, Applied? and Not
Interested? are protected from being overwritten. Columns you add yourself
(say, "Interview Date") are kept too.

**No duplicate rows.** Two rows count as the same job when either:

- the company and title match once spelling noise is ignored — so
  "Infosys Ltd" = "Infosys Limited", "Sr. Java Developer" = "Senior Java
  Developer", and "Java Developer (Remote) - Urgent Hiring" = "Java
  Developer" (when the company is missing, the city is compared too, so
  two unnamed companies' "Java Developer" jobs in different cities stay
  separate); or
- the apply link is the same once tracking bits like `?utm_source=...` or
  `&refId=...` are removed — this catches a repost whose title was edited.

If an older file already has duplicates, the next run merges them into one
row, keeping any Applied?/Not Interested? mark either copy had and the
earliest Date Added.

**Your file is protected.** Before each save, the previous
`Job_Matches.xlsx` is copied to `output/backups/` (the last 5 are kept), and
the new file is written in one step so a crash can't leave it half-written.
If a portal fails or is switched off for a run, its sheet stays as it was.
If the file is open in Excel when a run finishes, the tool waits and retries;
if it's still open, the results go to `Job_Matches.pending-<time>.xlsx` and
are merged in automatically next run. If the file is ever unreadable, it's
moved to `output/backups/` rather than deleted, and a new one is started.

**How long do jobs stay in the file?** A job you haven't marked Applied gets
dropped automatically once no run has found it for more than
`MAX_TRACKED_AGE_DAYS` (default 30) days (by Last Seen), just to stop the
file growing forever with postings that have expired or you've passed on. Anything marked `Applied? = Y` is never
dropped, regardless of age.

### How far back it looks

- **First run** (no `output/Job_Matches.xlsx` yet): looks back
  `FIRST_RUN_LOOKBACK_DAYS` (default **7 days**) so your tracker starts with a
  reasonable number of jobs instead of just the last few hours.
- **Every run after that**: only keeps jobs posted within
  `SUBSEQUENT_RUN_LOOKBACK_HOURS` (default **24 hours**) — the idea is you run
  it roughly daily and only want what's newly posted since last time. Jobs
  whose posted date we couldn't detect are kept either way (lots of sources
  don't reliably report one, and we'd rather keep an undated job than
  silently drop it). If you skip a few days, the window stretches to cover
  every day since your last run (up to the first-run window), so jobs posted
  while you weren't running it aren't missed.

Both are editable in `config.py` if you want a different window.

### Running it more than once a day

The tool will still run — nothing is blocked — but it prints a clear warning
if you run it again sooner than `MIN_HOURS_BETWEEN_RUNS` (default 20 hours)
after your last run, since the 24-hour lookback window above means a same-day
re-run will mostly just re-find what's already in your file:

```
WARNING: You last ran this 0.3 hour(s) ago. Running again this soon is fine,
but most sources only look back 24h, so you'll likely see few or no new jobs
beyond what's already in your Excel file. Recommended: run about once every
20+ hours.
```

### Turning sources on/off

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
    "internshala": True,
    "wellfound": True,
    "workindia": True,
    "apna": True,
    "unstop": True,
    "hirect": True,
}
```

All of these are India-focused except `jobspy`, `remotive` and `themuse`,
which work for any country.

**Confidence levels differ a lot between sources.** Naukri, Instahyre,
Cutshort, Foundit, Shine, Freshersworld and jobspy have each been fixed
against a real reported failure and are reasonably solid. Internshala,
Wellfound, WorkIndia, Apna, Unstop and Hirect are newer additions, built
from each site's known general structure but **not verified against the
live sites** — some of these platforms (Wellfound, WorkIndia, Apna, Hirect
in particular) are known to be app-first or aggressively bot-protected, so
a source consistently returning 0 jobs may mean the site just isn't a good
scraping target, not that something is broken. Check each
`scrapers/<name>.py` module's docstring for its specific confidence note,
and turn off any source here that's reliably useless for you to save on
run time.

**Google Jobs and Glassdoor** are supported by the underlying `jobspy`
package but off by default — in practice they tend to return fewer/staler
India results than LinkedIn+Indeed. To turn them on, edit `JOBSPY_SITES` in
`config.py`:

```python
JOBSPY_SITES = ["linkedin", "indeed", "google", "glassdoor"]
```

**A note on the `roles:` field** — the matcher strips generic title words
(Senior, Lead, Engineer, Developer, Technical, etc.) and matches on what's
left, so `Senior Angular Developer` will correctly match a listing titled
just "Frontend Developer (Angular)". You don't need to list every possible
title variant — a handful of roles covering your actual domain keywords
(e.g. `Angular Developer, Frontend Developer, UI Developer`) works at least
as well as eighteen near-duplicate phrasings, and keeps `search_profile.txt`
easier to read.

## Running the tests

The tests use made-up jobs and a temporary folder — they never touch your
`output/` file or the internet:

```
pip install pytest
python -m pytest
```

## Troubleshooting

| Problem | Fix |
|---|---|
| `'https:' is not recognized as an internal or external command` | You pasted only the URL instead of the full `git clone https://...` command — see the warning in Step 3. Run the full command starting with `git clone`. |
| `cd job-hunt-finder` says the path/system cannot find it | `git clone` either wasn't run, or failed/was incomplete (see the row above) — the folder was never created. Re-run Step 3 from the start. |
| `python3: command not found` (or `python`) | Python isn't installed or isn't on your PATH — redo Step 1, and on Windows make sure "Add Python to PATH" was checked. |
| `pip: command not found` | Try `pip3` instead, or `python3 -m pip install -r requirements.txt`. |
| `ModuleNotFoundError: No module named 'X'` | You ran `python run.py` directly instead of `run.bat`/`run.sh`, without activating the virtual environment first, or setup didn't fully complete. Run `setup.bat`/`./setup.sh` again, or activate the virtual environment manually (Step 4a) and re-run Step 4b. |
| `setup.bat`/`run.bat` window flashes and closes immediately | Something failed before the `pause` at the end could run — this usually means Command Prompt itself isn't finding the file. Make sure you're double-clicking it from *inside* the `job-hunt-finder` folder, not a shortcut to it. |
| `playwright install chromium` fails during setup | Needs internet access to download the browser — check your connection and re-run `setup.bat`/`./setup.sh` (it's safe to run again; it skips steps already done). |
| `ERROR: Could not open requirements file: ... requirements.txt` | Your terminal isn't inside the `job-hunt-finder` folder — either `cd job-hunt-finder` failed (see above) or you opened a new terminal and didn't `cd` back into it. Run `cd job-hunt-finder` and try again. |
| `FileNotFoundError: ... search_profile.txt` | You haven't done Step 2 ("Tell it what you're looking for") — copy the example file and fill it in. |
| `[profile] No resume found in input/ and no 'skills:' line set` | Either add `input/resume.pdf`/`.docx` (named exactly that), or fill in `skills:` by hand in `search_profile.txt`. |
| A source's sheet is empty / `Run_Summary` shows 0 for a source | Normal and expected sometimes — portal scrapers depend on public pages/APIs that change or rate-limit. Check `logs/` for details, or just re-run later. This isn't something you need to "fix". |
| Permission denied installing packages | Don't use `sudo pip install`. Use the virtual environment from Step 4 instead. |

## Notes & limitations

- Portal scrapers depend on public pages/APIs that can change or rate-limit
  you. If a source returns 0 jobs, the run still completes — check the
  `Run_Summary` sheet and the `logs/` folder for what happened. **Naukri in
  particular actively fights scrapers**, which is why it has three fallback
  tiers (JSON API → plain HTML → headless browser via Playwright) instead of
  one — check `logs/run_log_*.txt` for `[Naukri]` lines to see which tier
  actually ran and what it found. If even the Playwright tier comes back
  empty, that's Naukri's bot-detection winning that round, not a bug —
  re-running later sometimes gets through.
- Experience estimation from a resume is a heuristic (it looks for an
  explicit "X years of experience" line, or sums date ranges like "2021 –
  Present"). If it gets it wrong, just set `experience_years:` by hand in
  `input/search_profile.txt`.
- Some portals' own data has quirks we can't fully control — e.g. a location
  field that repeats itself ("Gurugram, India, Gurugram"). We collapse exact
  duplicate segments automatically; anything odder than that is the
  portal's own data, not something broken on our end.
- Your resume and `search_profile.txt` are listed in `.gitignore` — they
  won't be committed if you fork/push this repo.
- `output/Job_Matches.xlsx` is also gitignored — it's your personal tracker,
  not something to commit either.
