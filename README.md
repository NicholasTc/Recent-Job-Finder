# Recent Job Finder

A local dashboard that aggregates recent **entry-level software engineering jobs (US / remote)** from many sources into one table, sorted newest-first, with links to the real postings. Jobs are never deleted — refreshes only add.

## Sources

| Source | Key needed | What it covers |
|---|---|---|
| SimplifyJobs New-Grad-Positions | none | Community-curated new-grad SWE list, updated several times daily, tags visa sponsorship |
| Greenhouse / Lever / Ashby boards | none | Direct from company career pages (see `companies.json` — add any company you want) |
| JSearch (RapidAPI) | `RAPIDAPI_KEY` | Google for Jobs index: LinkedIn, Indeed, Glassdoor, ZipRecruiter, company sites |
| Adzuna | `ADZUNA_APP_ID` + `ADZUNA_APP_KEY` | Adzuna's own large aggregated index |

## Run

```bash
python3 -m venv .venv          # first time only
.venv/bin/pip install -r requirements.txt
.venv/bin/python app.py
```

Open http://127.0.0.1:5001 — it auto-refreshes on open if data is >30 min old (button forces it). First refresh takes ~15–30 s.

## API keys (optional but recommended)

```bash
cp .env.example .env   # then fill in keys — instructions inside the file
```

Restart `app.py` after editing `.env`.

## Customizing

- **`companies.json`** — company boards to poll directly. Find a company's token in its careers URL (`job-boards.greenhouse.io/<token>`, `jobs.lever.co/<token>`, `jobs.ashbyhq.com/<token>`).
- **`filters.py`** — title/location/sponsorship regexes.
- **`MAX_AGE_DAYS`** in `.env` — how far back to ingest (default 30).

## Notes

- Sponsorship column: `yes`/`no` only when a posting says so explicitly (or SimplifyJobs tags it); `unknown` otherwise. Don't filter out `unknown` — most postings simply don't say.
- LinkedIn/Indeed have no public APIs; their postings arrive via JSearch. Handshake is login-gated with no API and is not covered.
- Data lives in `jobs.db` (SQLite). Delete it to start fresh.
