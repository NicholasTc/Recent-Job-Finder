# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A personal, local-only job aggregator for the user's own job hunt: it pulls **recent entry-level software engineering roles (US / US-remote)** from multiple sources into one SQLite-backed table served by Flask at http://127.0.0.1:5001.

**README.md is the detailed technical reference** — file map, per-source API details, the full filter pipeline, DB semantics, and maintenance recipes. Read it before touching `fetchers.py` or `filters.py`. This file holds the context that isn't derivable from code: who the user is, what they decided, and why things are the way they are.

## The user & their hard requirements

- Entry-level job seeker, skills: **MERN stack / Next.js** (any web framework acceptable).
- Target roles, in priority order: full-stack developer, AI integration engineer (LLM-based), web developer, forward deployed engineer, general software engineer/developer. Mobile (iOS/Android) explicitly included as adjacent; **ML-without-LLM, data engineer, QA explicitly excluded** (user's choice when asked).
- **Needs visa sponsorship** → jobs requiring US citizenship/clearance or explicitly refusing sponsorship are **rejected at ingest**, and defense/ITAR companies (incl. SpaceX, Palantir, Anduril) are hard-blocked — user approved blocking all of them.
- Wants **0–2 years experience** roles, preferably new-grad.
- Cares about data accuracy/coverage far more than UI polish (explicit preference — don't spend effort styling).
- Filtering philosophy: sponsorship `unknown` means "posting didn't say" and must stay visible; only explicit `no` is disqualifying.

## Non-negotiable invariants

1. **Jobs are never deleted.** Old links must survive refreshes. Rows failing newer rules get `hidden=1` via `db.refilter(evaluate)` — never `DELETE`.
2. **Refresh cooldown (30 min)** protects the JSearch free-tier quota (a few hundred requests/month; each refresh spends `len(JSEARCH_QUERIES) × JSEARCH_PAGES_PER_QUERY` = 6). Don't shorten casually; don't add queries without noting the quota cost to the user.
3. **All gatekeeping goes through `filters.evaluate()`** — one entry point returning `(role_type, sponsorship)` or `None`. Don't scatter ad-hoc checks in fetchers.
4. SimplifyJobs is exempt from the entry-signal requirement (repo is new-grad-curated); every other source passes `require_entry_signal=True`.
5. After any filter tightening, run the refilter recipe (README §7) so stored rows obey the new rules.

## Commands

```bash
.venv/bin/python app.py        # run server on port 5001 (deps already in .venv)
```

No tests or linters exist. Smoke-test and refilter one-liners are in README §7.

**Restart gotcha:** the server shows up in `ps` as `Python app.py` (capital P). Use `pkill -if "python app.py"` (note `-i`) or kill by PID — a case-sensitive pkill misses it, the new server dies with "Address already in use", and the stale one keeps serving old code/data. This has actually bitten us once.

## History / decision log (newest first)

- **2026-07-26 — filter overhaul.** User complained results were full of non-SWE (field service, HVAC, hardware, faculty) and non-entry (`Engineer 2/3`, `Level 3`, `Mid`) roles. Rebuilt `filters.py` around role buckets + discipline/seniority exclusions + defense blocklist + description-based experience check (`required_years_ok`, max 2 years). Refiltered DB: 360 rows hidden, ~216 visible (151 swe / 37 ai-llm / 10 full-stack / 8 fde / 6 mobile / 4 web). JSearch yield dropped 43→5 — correct behavior, most were clearance/defense jobs.
- **2026-07-25 — JSearch v2 migration.** RapidAPI's JSearch **removed `/search`** (404 "Endpoint does not exist"); now `/search-v2`, response `{data: {jobs: [...], cursor}}` with cursor pagination. Field names per job unchanged. `RAPIDAPI_KEY` is configured in `.env` and verified working.
- **2026-07-25 — Adzuna still keyless.** User will sign up later; fetcher raises `SkipSource` → shows as "skipped", not an error. Justification for having both aggregators (user asked): different indexes, quota asymmetry (Adzuna generous, JSearch tight), failure independence; Adzuna is the lowest-value source and optional.
- **2026-07-24 — initial build.** Sources chosen after verifying no public LinkedIn/Indeed APIs exist (coverage comes via JSearch → Google for Jobs). **Handshake is deliberately out of scope** (login-gated, no API) — don't propose scraping it. Lever board tokens can 404 or return HTTP-200 error dicts; verify response body is a list before adding to `companies.json`.
- Nothing has ever been committed to git (user hasn't asked; repo has no commits).

## Known rough edges / possible next steps

- Federal-ish contractors not on the blocklist (e.g. "AMERICAN SYSTEMS") still appear with sponsorship `unknown`; when the user reports one as citizenship-only, add it to `DEFENSE_COMPANIES` and refilter.
- JSearch results skew geographically (Google applies location weighting to query-only searches); fix would be metro-anchored queries, at quota cost.
- Adzuna keys pending; once added, verify its yield survives `require_entry_signal=True` filtering.
- `role_type` for pre-overhaul hidden rows was assigned from title only; fine in practice.
