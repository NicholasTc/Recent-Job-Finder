# Recent Job Finder

A local, single-user dashboard that aggregates **recent entry-level software engineering jobs (US / US-remote)** from multiple sources into one SQLite-backed table, sorted newest-first, with links to the real postings. Built for a job hunt that requires **visa sponsorship** and targets **0–2 years experience** roles. UI is deliberately bare; correctness of the pulled jobs is the priority.

- Run: `.venv/bin/python app.py` → open **http://127.0.0.1:5001**
- Jobs are **never deleted** — refreshes only add rows or update metadata. Rows that fail newer filter rules get soft-hidden (`hidden=1`), never removed.

---

## 1. File map

| File | Purpose |
|---|---|
| `app.py` | Flask server (port 5001), routes, refresh cooldown logic |
| `fetchers.py` | One fetcher per source + `fetch_all()` parallel orchestrator |
| `filters.py` | All gatekeeping: role buckets, seniority, disciplines, defense blocklist, US location, sponsorship, experience |
| `db.py` | SQLite layer: schema, idempotent migrations, dedupe/upsert, refilter |
| `companies.json` | ATS board tokens polled directly (Greenhouse/Lever/Ashby) |
| `templates/index.html` | The single page: table + client-side JS filters |
| `.env` (from `.env.example`) | API keys: `RAPIDAPI_KEY`, `ADZUNA_APP_ID`, `ADZUNA_APP_KEY`, optional `MAX_AGE_DAYS` |
| `jobs.db` | SQLite database (gitignored) |

## 2. Data flow

```
fetchers.py (parallel, per source)
   └─ every candidate posting → filters.evaluate(...)  → None (reject)
                                                       → (role_type, sponsorship) (accept)
db.upsert_jobs(jobs)          ← accepted jobs only
app.py GET /                  ← db.all_jobs() (hidden=0 only)
templates/index.html          ← client-side filtering, links out to real postings
```

## 3. Sources

| Source | Auth | What it is | Entry-signal required? |
|---|---|---|---|
| **SimplifyJobs** | none | GitHub repo `SimplifyJobs/New-Grad-Positions`, machine-readable `listings.json` (raw URL in `fetchers.py`), community-curated new-grad SWE roles, updated several times daily. Fields used: `active`, `is_visible`, `date_posted` (unix), `title`, `company_name`, `locations[]`, `url`, `sponsorship` tag | No (repo is already new-grad-curated) |
| **Greenhouse** | none | `boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true` per company in `companies.json`. Fields: `title`, `location.name`, `absolute_url`, `first_published`, `content` (HTML description) | Yes |
| **Lever** | none | `api.lever.co/v0/postings/{token}?mode=json`. Fields: `text` (title), `categories.location`, `hostedUrl`, `createdAt` (ms), `country`, `descriptionPlain`. **Gotcha:** invalid tokens can return HTTP 200 with an error *dict* — a valid board returns a *list* | Yes |
| **Ashby** | none | `api.ashbyhq.com/posting-api/job-board/{token}`. Fields: `title`, `location`, `isRemote`, `isListed`, `jobUrl`, `publishedAt`, `descriptionPlain` | Yes |
| **JSearch** | `RAPIDAPI_KEY` | RapidAPI proxy of Google for Jobs → indexes LinkedIn, Indeed, Glassdoor, ZipRecruiter, company sites. **Endpoint is `/search-v2`** (`/search` was removed and 404s): response is `{data: {jobs: [...], cursor}}`, paginate by passing `cursor` back. Queries in `JSEARCH_QUERIES`; requests per refresh = queries × `JSEARCH_PAGES_PER_QUERY` (currently 3×2=6). Free tier ≈ a few hundred requests/month | Yes |
| **Adzuna** | `ADZUNA_APP_ID`+`ADZUNA_APP_KEY` | `api.adzuna.com/v1/api/jobs/us/search/1`, params `what`, `max_days_old`, `sort_by=date`. Independent aggregator index; generous free tier. *(Keys not yet configured as of Jul 2026 — signup instructions in `.env.example`)* | Yes |

Missing keys raise `SkipSource` inside the fetcher → shown as `skipped (...)` in the UI's per-source report, distinct from real `ERROR — ...` lines. Every fetcher failure is isolated; one broken source never blocks the rest.

LinkedIn/Indeed have no public APIs (coverage arrives via JSearch). Handshake is login-gated with no API — deliberately out of scope.

## 4. The filter pipeline (`filters.evaluate`)

`evaluate(title, company, location, description=None, sponsorship_tag=None, require_entry_signal=False)` returns `(role_type, sponsorship)` or `None`. Order of checks:

1. **Role classification** (`classify_role`) — reject if `SENIORITY_EXCLUDE` matches (senior/staff/principal/lead/manager/architect/mid/expert, level markers `2 3 II III IV`, `Level 2+`) or `DISCIPLINE_EXCLUDE` matches (hardware/ASIC/FPGA/analog/PCB/silicon, embedded/firmware, field service/technician/HVAC, systems engineer, support engineer, test/QA/SDET, data engineer, analytics, ML engineer/data scientist, research/academia/postdoc/professor, intern/co-op, analyst/sales/PM/specialist/operations, …) or `CLEARANCE` matches (TS/SCI, clearance, polygraph, US citizen, ITAR). Otherwise match the **first** bucket in order:
   - `full-stack` — full stack, MERN, Next.js, React, Node
   - `web` — web developer/engineer, frontend, backend, UI engineer, JS/TS
   - `ai-llm` — AI, LLM, GenAI, agentic, prompt engineer, applied AI
   - `forward-deployed` — forward deployed, FDE, solutions engineer
   - `mobile` — mobile, iOS, Android, Kotlin, Flutter, React Native
   - `swe` — software engineer/developer, application developer, `<language> developer`
   No bucket → reject. (These buckets mirror the user's target roles; ML-without-LLM, data eng, QA were explicitly excluded by user choice; mobile explicitly included.)
2. **Defense/ITAR blocklist** (`DEFENSE_COMPANIES`) — company regex: RTX/Raytheon, Northrop, L3Harris, Boeing, Leidos, CACI, General Dynamics, Anduril, SpaceX, Palantir, Lockheed, Booz Allen, Peraton, SAIC, MITRE, … These require US citizenship/US-person status essentially always, which fails the sponsorship requirement. User approved blocking **all** of them, including SpaceX/Palantir.
3. **US location** (`is_us_location`) — reject on `NON_US` country/city match; accept on `US_POSITIVE` (state codes, major cities, "United States", SF/NYC/LA) or `remote`.
4. **Entry signal** — only when `require_entry_signal=True` (all sources except SimplifyJobs): title must match `ENTRY_TITLE` (new grad, entry level, junior, associate, early career, `engineer/developer I|1|0`, graduate program, campus, `2025/26/27 grad`) **or** description must match `ENTRY_DESC` (new grad, entry-level, recent graduate, `0-1/0-2 years`, no experience required).
5. **Sponsorship** — from SimplifyJobs' tag (`Offers Sponsorship`→yes, `Does Not Offer`/`Citizenship`→no, else unknown) or from description regexes (`SPONSOR_NO` incl. clearance language, `SPONSOR_YES`). **`no` → reject entirely** (hard user requirement; not just tagged). Surviving jobs are `yes` or `unknown` — `unknown` means the posting didn't say, NOT that sponsorship is unavailable; don't hide unknowns.
6. **Experience** (`required_years_ok`) — scan description for `N(+) years ... experience` patterns; reject if the minimum found exceeds 2. No/ambiguous description passes.

## 5. Database (`db.py`)

Table `jobs`: `id, dedupe_key (UNIQUE), title, company, location, url, source, posted_at (unix), sponsorship, role_type, first_seen, last_seen, applied, hidden`. Table `meta`: key/value (`last_refresh` epoch, `last_statuses` text).

- **Dedupe key** = sha1 of lowercase-alphanumeric-normalized `company|title|location` — collapses the same job across sources.
- **Upsert semantics** (`upsert_jobs`): insert new; on conflict update `last_seen`, keep earliest `posted_at`, take new `role_type` if present, overwrite `sponsorship` only if stored value is `unknown`, and **set `hidden=0`** (reappearing job un-hides).
- **`refilter(evaluate_fn)`** — re-applies current rules to every stored row using title/company/location only (descriptions aren't stored); failures → `hidden=1`, passes → `hidden=0` + refreshed `role_type`. Run after any filter tightening. Also hides rows whose stored sponsorship is `no`.
- **Migrations**: `connect()` runs `CREATE TABLE IF NOT EXISTS` + adds missing columns via `PRAGMA table_info` — safe to call always.

## 6. Server (`app.py`)

- `GET /` — renders all visible jobs; template auto-fires a refresh via JS if `last_refresh` older than `REFRESH_COOLDOWN` (30 min — protects JSearch quota; don't shorten casually).
- `POST /refresh` (`?force=1` bypasses cooldown) — runs `fetch_all()` under a lock, upserts, stores statuses; returns `{fetched, new, statuses}`.
- `POST /applied/<id>` — body `{"applied": bool}`, toggles the row's applied flag.
- Custom Jinja filter `timestamp` (unix → "Jul 25") registered in `app.py` — required by the template.
- `load_dotenv()` runs before fetcher import so keys are visible.

**Restarting:** the process appears as `Python app.py` (capital P) in `ps` — use `pkill -if "python app.py"` (case-insensitive) or kill by PID, else the old server keeps port 5001 and serves stale code while the new one dies with "Address already in use".

## 7. Maintenance recipes

```bash
# Smoke-test the pipeline without the server (no DB writes):
.venv/bin/python -c "from fetchers import fetch_all; j,s = fetch_all(); print(len(j)); [print(x) for x in sorted(s)]"

# Re-apply filters to stored rows after editing filters.py:
.venv/bin/python -c "
from dotenv import load_dotenv; load_dotenv()
import db; from filters import evaluate
print(db.refilter(evaluate))"

# Add a company board: find its token in the careers URL
#   job-boards.greenhouse.io/<token> | jobs.lever.co/<token> | jobs.ashbyhq.com/<token>
# then add to companies.json. Verify first (body must be a list/have jobs, not an error dict):
curl -s "https://api.lever.co/v0/postings/<token>?mode=json" | head -c 300
```

- To block a newly-discovered citizenship-only company: add it to `DEFENSE_COMPANIES` in `filters.py`, then run the refilter recipe.
- Current state (2026-07-26): ~216 visible jobs (151 swe, 37 ai-llm, 10 full-stack, 8 fde, 6 mobile, 4 web); 360 pre-overhaul rows soft-hidden; `RAPIDAPI_KEY` configured, Adzuna keys pending.
