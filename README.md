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

| Source | Auth | What it is |
|---|---|---|
| **SimplifyJobs** | none | GitHub repo `SimplifyJobs/New-Grad-Positions`, machine-readable `listings.json` (raw URL in `fetchers.py`), community-curated new-grad SWE roles, updated several times daily. Fields used: `active`, `is_visible`, `date_posted` (unix), `title`, `company_name`, `locations[]`, `url`, `sponsorship` tag |
| **NewGrad2027** | none | GitHub repo `vanshb03/New-Grad-2027` (`fetch_vansh()`), same `listings.json` schema/tooling lineage as SimplifyJobs but separately maintained. Verified 2026-07-26: ~1,089 of its ~1,123 entries are URLs not present in SimplifyJobs' feed — a near-free coverage expansion. Repo has been renamed before (`New-Grad-2026`→`New-Grad-2027`); raw URL 301-redirects old names, but if it ever hard-404s check https://github.com/vanshb03 for the current name |
| **Greenhouse** | none | `boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true` per company in `companies.json` (65 companies as of 2026-07-26). Fields: `title`, `location.name`, `absolute_url`, `first_published`, `content` (HTML description) |
| **Lever** | none | `api.lever.co/v0/postings/{token}?mode=json` (8 companies). Fields: `text` (title), `categories.location`, `hostedUrl`, `createdAt` (ms), `country`, `descriptionPlain`. **Gotcha:** invalid tokens can return HTTP 200 with an error *dict* — a valid board returns a *list* |
| **Ashby** | none | `api.ashbyhq.com/posting-api/job-board/{token}` (44 companies, heavily weighted toward AI-native startups — Cohere, Perplexity, Harvey, ElevenLabs, LangChain, Cursor, Crusoe, etc. — a strong match for the ai-llm role bucket). Fields: `title`, `location`, `isRemote`, `isListed`, `jobUrl`, `publishedAt`, `descriptionPlain` |
| **JSearch** | `RAPIDAPI_KEY` | RapidAPI proxy of Google for Jobs → indexes LinkedIn, Indeed, Glassdoor, ZipRecruiter, company sites. **Endpoint is `/search-v2`** (`/search` was removed and 404s): response is `{data: {jobs: [...], cursor}}`, paginate by passing `cursor` back. Queries in `JSEARCH_QUERIES`; requests per refresh = queries × `JSEARCH_PAGES_PER_QUERY` (currently 3×2=6). Free tier ≈ a few hundred requests/month |
| **Adzuna** | `ADZUNA_APP_ID`+`ADZUNA_APP_KEY` | `api.adzuna.com/v1/api/jobs/us/search/1`, params `what`, `max_days_old`, `sort_by=date`. Independent aggregator index; generous free tier. *(Keys not yet configured as of Jul 2026 — signup instructions in `.env.example`)* |

Missing keys raise `SkipSource` inside the fetcher → shown as `skipped (...)` in the UI's per-source report, distinct from real `ERROR — ...` lines. Every fetcher failure is isolated; one broken source never blocks the rest.

LinkedIn/Indeed have no public APIs (coverage arrives via JSearch). Handshake is login-gated with no API — deliberately out of scope.

**Evaluated and rejected (2026-07-26):** SmartRecruiters' public postings API works and is keyless, but a 21-company test sample returned 0 postings for nearly all of them — not worth the added ATS-type code for the real-world yield. Workday's `cxs` search endpoint 422'd on a naive request; it needs a bespoke per-tenant facet payload reverse-engineered company by company, which is high maintenance cost for uncertain payoff. Revisit either if a specific target company is confirmed to use them.

## 4. The filter pipeline (`filters.evaluate`)

`evaluate(title, company, location, description=None, sponsorship_tag=None, require_entry_signal=False)` returns `(role_type, sponsorship)` or `None`. Order of checks:

1. **Role classification** (`classify_role`) — reject if `SENIORITY_EXCLUDE` matches (senior/staff/principal/lead/manager/architect/mid/expert/**intermediate**, level markers `2 3 II III IV`, `Level 2+`) or `DISCIPLINE_EXCLUDE` matches (hardware/ASIC/FPGA/analog/PCB/silicon, embedded/firmware, field service/technician/HVAC, systems engineer, support engineer, test/QA/SDET, data engineer, analytics, ML engineer/data scientist, research/academia/postdoc/professor, intern/co-op, analyst/sales/PM/specialist/operations, …) or `BUSINESS_FUNCTION_EXCLUDE` matches (account executive, counsel, producer, creative, strategist, transformation owner, rvp/svp/evp, chief-officer titles — see decision log) or `CLEARANCE` matches (TS/SCI, clearance, polygraph, US citizen, ITAR). Before the seniority check, `_MOTS` strips the literal phrase "member of technical staff" so that AI-lab title track doesn't trip the "staff" seniority keyword (see decision log). Otherwise match the **first** bucket in order:
   - `full-stack` — full stack, MERN, Next.js, React, Node
   - `web` — web developer/engineer, frontend, backend, UI engineer, JS/TS
   - `ai-llm` — AI, LLM, GenAI, agentic, prompt engineer, applied AI
   - `forward-deployed` — forward deployed, FDE, solutions engineer
   - `mobile` — mobile, iOS, Android, Kotlin, Flutter, React Native
   - `swe` — software engineer/developer, application developer, `<language> developer`
   No bucket → reject. (These buckets mirror the user's target roles; ML-without-LLM, data eng, QA were explicitly excluded by user choice; mobile explicitly included.)
2. **Defense/ITAR blocklist** (`DEFENSE_COMPANIES`) — company regex: RTX/Raytheon, Northrop, L3Harris, Boeing, Leidos, CACI, General Dynamics, Anduril, SpaceX, Palantir, Lockheed, Booz Allen, Peraton, SAIC, MITRE, … These require US citizenship/US-person status essentially always, which fails the sponsorship requirement. User approved blocking **all** of them, including SpaceX/Palantir.
3. **US location** (`is_us_location`) — reject on `NON_US` country/city match; accept on `US_POSITIVE` (state codes, major cities, "United States", SF/NYC/LA) or `remote`.
4. **Entry signal** — `require_entry_signal` is passed as `False` from every fetcher as of 2026-07-26 (see decision below); when `True`, title must match `ENTRY_TITLE` (new grad, entry level, junior, associate, early career, `engineer/developer I|1|0`, graduate program, campus, `2025/26/27 grad`) **or** description must match `ENTRY_DESC` (new grad, entry-level, recent graduate, `0-1/0-2 years`, no experience required). The parameter is kept (not deleted) in case a specific noisy source needs it re-enabled later.
5. **Sponsorship** — from SimplifyJobs'/NewGrad2027's tag (`Offers Sponsorship`→yes, `Does Not Offer`/`Citizenship`→no, else unknown) or from description regexes (`SPONSOR_NO` incl. clearance language, `SPONSOR_YES`). **`no` → reject entirely** (hard user requirement; not just tagged). Surviving jobs are `yes` or `unknown` — `unknown` means the posting didn't say, NOT that sponsorship is unavailable; don't hide unknowns.
6. **Experience** (`required_years_ok`) — scan **both title and description** for `N(+) years ... experience` or `N(+) YOE` patterns; reject if the minimum found exceeds 2. No/ambiguous text passes. (Title is checked too as of 2026-07-26 — see decision log; description-only missed titles that state years directly, e.g. "(8+ YOE)".)

**2026-07-26 decision — regex accuracy fixes, evidence-based.** Rather than reach for embeddings, we first audited the filter against 1,520 real live postings (Cohere, Harvey, Cursor, Notion, ElevenLabs, GitLab, Brex, Vercel, Airtable) to find concrete bugs. Verified false positives removed (11 via `classify_role` + 4 via the new title-level years check, 15 total, zero unintended removals from the ~114 other legitimate matches in that sample): "AI Transformation Owner, CRO," "Strategic Account Executive, AI Native," "Counsel, Privacy and AI Regulation," "AI/Forward Deployed Creative Producer," "Forward Deployed Strategist," "RVP, Forward Deployed Engineering," 3× "Intermediate ... Engineer," 4× "Software Engineer, ... (8+ YOE)." Verified false negative fixed: "Member of Technical Staff, Software Engineer"-style titles (a real, recurring AI-lab title pattern) were being blanket-rejected because "staff" tripped `SENIORITY_EXCLUDE`. This confirmed the earlier hypothesis that these were precise, deterministic errors — better regex, not embeddings, was the right fix. Embeddings remain parked for the smaller long-tail vocabulary-gap category (titles like "Audio Inference Engineer," "Trust Engineer," "Growth Engineer" that are plausibly in-scope but use no bucket keyword at all) — under 1% of the audited rejected pool, not yet worth the added complexity/cost.

**2026-07-26 decision — entry-signal gate dropped for all sources.** Testing showed most company boards (Cohere, GitLab, etc.) don't label seniority in titles at all — postings just say "Software Engineer, Data Infrastructure" with no level marker — so requiring *positive* entry-level evidence rejected almost everything even when nothing marked the role senior either. Verified impact across Greenhouse/Ashby/Lever: 208→265 total passing jobs (+57), with seniority still caught by `SENIORITY_EXCLUDE` + `required_years_ok` rather than by requiring an explicit junior/new-grad keyword. Trade-off: some unmarked mid-level roles with no years-required text may now slip through undetected — this is the precision the planned embeddings/LLM layer (below) is meant to recover.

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
- Current state (2026-07-26, after source expansion + regex accuracy fixes): 280 visible jobs across SimplifyJobs (210), Ashby (35), Greenhouse (24), Lever (3), JSearch (6), NewGrad2027 (2). By role: 188 swe, 53 ai-llm, 14 forward-deployed, 12 full-stack, 7 mobile, 6 web. `RAPIDAPI_KEY` configured (env var name is `RAPIDAPI_KEY`, note user's OpenAI key is currently saved under the wrong name `OPEN_AI_API_KEY` — needs renaming to `OPENAI_API_KEY` before the future embeddings phase can use it). Adzuna keys pending. ~363 rows from earlier filter passes remain soft-hidden.

## 8. Planned next phase — raw pool + embeddings/LLM filtering (not yet built)

Currently filtering happens **inside** the fetchers, at ingest — rejected postings are never stored, only what already passed `evaluate()` exists anywhere in `jobs.db`. This blocks any future smarter re-filtering pass from reconsidering a posting the regex got wrong, and is the reason the entry-signal gate had to be relaxed above rather than fixed with better keywords — regex can't distinguish "unmarked because it's actually senior" from "unmarked because this company just doesn't label levels."

Agreed direction for the next phase (user decisions from 2026-07-26, not yet implemented):
- **Decouple ingest from filtering.** Add raw storage for every posting from every source, gated only by a light discipline-level pre-filter (must plausibly be tech/software work at all — not today's full role-bucket/seniority/citizenship rule set). This maximizes the pool available to the smarter filter without exploding storage/embedding cost on obviously irrelevant roles (sales, faculty, HVAC, etc.).
- **Split the two kinds of judgment the filter makes**, because they need different tools:
  - *Semantic role-fit* ("is this ambiguous title actually full-stack/AI-integration work in spirit?") — good fit for **embeddings** similarity against reference descriptions of the target roles.
  - *Hard boolean facts* (citizenship/sponsorship requirement, years-of-experience threshold) — embeddings are the wrong tool for this; it's a structured-extraction task. Plan: keep the existing regex as a free first pass, and spend an **LLM structured-extraction call** (OpenAI, per user's choice) only on postings the regex leaves as `unknown` — not on the whole pool every refresh, to control cost.
- **LangChain: decided against.** The actual need here is two single API calls (embed a string; extract structured fields from a description) — not multi-step agentic chains with branching tool use. Call the OpenAI SDK directly instead; less dependency weight, easier to debug, no framework version churn.
- **Provider:** OpenAI, per user's choice — needs an `OPENAI_API_KEY` in `.env` when this phase is built.

This is a real architecture change (new DB table/schema, new dependency, new cost model) and hasn't been scoped into concrete file-level changes yet — treat it as a separate planning pass, not a drop-in patch.
