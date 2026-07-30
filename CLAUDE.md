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
4. `require_entry_signal` is `False` everywhere as of 2026-07-26 (see decision log) — don't flip it back to `True` without re-running the yield comparison, it was a measured trade-off, not an oversight.
5. After any filter tightening, run the refilter recipe (README §7) so stored rows obey the new rules.
6. **Filtering happens at ingest, not after storage** — rejected postings are never saved anywhere. This is a known limitation, not yet fixed (see "planned next phase" below); don't assume rejected jobs are recoverable from the DB.

## Commands

```bash
.venv/bin/python app.py        # run server on port 5001 (deps already in .venv)
```

No tests or linters exist. Smoke-test and refilter one-liners are in README §7.

**Restart gotcha:** the server shows up in `ps` as `Python app.py` (capital P). Use `pkill -if "python app.py"` (note `-i`) or kill by PID — a case-sensitive pkill misses it, the new server dies with "Address already in use", and the stale one keeps serving old code/data. This has actually bitten us once.

## History / decision log (newest first)

- **2026-07-26 — regex accuracy fixes, chosen over embeddings, evidence-based.** User asked directly: is embeddings/semantic filtering actually needed, or is the current regex good enough? Instead of guessing, audited 1,520 real live postings and found the false positives/negatives were almost all precise, deterministic bugs — not cases needing semantic judgment. Fixed: added `intermediate` to `SENIORITY_EXCLUDE`; added `_MOTS` strip so "Member of Technical Staff" (a real AI-lab title pattern) stops tripping the "staff" seniority keyword; added `BUSINESS_FUNCTION_EXCLUDE` (account executive, counsel, producer, creative, strategist, transformation owner, rvp/svp/evp, chief-officer/ceo/cfo/coo/cro/cto) to stop non-engineering roles matching buckets via incidental keyword overlap (e.g. "AI Transformation Owner, CRO" matching ai-llm); extended `required_years_ok` to also check the title (catches "(8+ YOE)" which description-only checking missed) and added a "yoe" alias to `YEARS_REQ`. Verified before/after: 15 confirmed false positives removed, zero unintended removals from ~114 other legitimate matches in the same sample; MOTS false-negative fix confirmed working via direct test. **Conclusion, worth remembering:** embeddings would only help the small long-tail category (titles like "Audio Inference Engineer" that are plausibly in-scope but share no bucket keyword at all — under 1% of the audited rejected pool). Don't reach for embeddings again without first checking whether the actual failure is a precise/deterministic one (regex's job) vs. a genuine semantic-ambiguity one (embeddings' job) — most of what looked like "the filter is inaccurate" turned out to be the former.
- **2026-07-26 — source expansion + entry-signal gate dropped.** User asked for a review of data-pull quality/coverage and floated using LangChain + embeddings for smarter filtering. Findings, all empirically verified (not assumed): (1) filtering happens at ingest so there's no raw pool for a future smarter filter to work from — flagged as the real fix, scoped as a separate next phase, not built yet; (2) added `vanshb03/New-Grad-2027` as a new source (`fetch_vansh`, same schema as SimplifyJobs, ~1,089 non-overlapping URLs); (3) `companies.json` expanded 40→117 companies (Greenhouse 25→65, Lever 5→8, Ashby 10→44), all bulk-verified live before adding, Ashby now weighted toward AI-native companies (Cohere, Perplexity, Harvey, ElevenLabs, LangChain, Cursor, Crusoe); (4) SmartRecruiters tested (21 companies, keyless API works but near-zero real yield) and Workday tested (422, needs bespoke per-tenant payload) — both deprioritized with reasoning in README §3; (5) discovered the entry-signal requirement was rejecting almost everything from direct company boards because most companies don't label seniority in titles at all (e.g. Cohere: "Software Engineer, Data Infrastructure", no level marker) — measured the actual trade-off (208→265 jobs, +57) and, with user approval, dropped `require_entry_signal` to `False` everywhere, relying on `SENIORITY_EXCLUDE` + `required_years_ok` instead. User's plan for the next phase: raw storage decoupled from filtering (light discipline-only pre-filter), embeddings for semantic role-fit, an OpenAI structured-extraction LLM call (only on `unknown`-sponsorship postings, for cost control) for the hard citizenship/years facts, and explicitly **not** LangChain (unneeded orchestration weight for what's just two single API calls). None of phase 2 is implemented yet.
- **2026-07-26 — filter overhaul.** User complained results were full of non-SWE (field service, HVAC, hardware, faculty) and non-entry (`Engineer 2/3`, `Level 3`, `Mid`) roles. Rebuilt `filters.py` around role buckets + discipline/seniority exclusions + defense blocklist + description-based experience check (`required_years_ok`, max 2 years). Refiltered DB: 360 rows hidden, ~216 visible (151 swe / 37 ai-llm / 10 full-stack / 8 fde / 6 mobile / 4 web). JSearch yield dropped 43→5 — correct behavior, most were clearance/defense jobs.
- **2026-07-25 — JSearch v2 migration.** RapidAPI's JSearch **removed `/search`** (404 "Endpoint does not exist"); now `/search-v2`, response `{data: {jobs: [...], cursor}}` with cursor pagination. Field names per job unchanged. `RAPIDAPI_KEY` is configured in `.env` and verified working.
- **2026-07-25 — Adzuna still keyless.** User will sign up later; fetcher raises `SkipSource` → shows as "skipped", not an error. Justification for having both aggregators (user asked): different indexes, quota asymmetry (Adzuna generous, JSearch tight), failure independence; Adzuna is the lowest-value source and optional.
- **2026-07-24 — initial build.** Sources chosen after verifying no public LinkedIn/Indeed APIs exist (coverage comes via JSearch → Google for Jobs). **Handshake is deliberately out of scope** (login-gated, no API) — don't propose scraping it. Lever board tokens can 404 or return HTTP-200 error dicts; verify response body is a list before adding to `companies.json`.
- Nothing has ever been committed to git (user hasn't asked; repo has no commits).

## Known rough edges / possible next steps

- **User's OpenAI key is saved under the wrong variable name** — `.env` has `OPEN_AI_API_KEY`, code/future phase will expect `OPENAI_API_KEY`. Flag this before building anything that reads it.
- **The raw-pool + embeddings/LLM filtering phase (README §8) is planned but not built**, and per the 2026-07-26 regex-fix decision above, may be lower priority than it seemed — the concrete errors found so far were fixable with regex, not semantic matching. Only the small long-tail vocabulary-gap category (plausible-but-unworded titles) actually needs it. Re-read README §8 and the decision log above before starting it.
- Federal-ish contractors not on the blocklist (e.g. "AMERICAN SYSTEMS") still appear with sponsorship `unknown`; when the user reports one as citizenship-only, add it to `DEFENSE_COMPANIES` and refilter.
- JSearch results skew geographically (Google applies location weighting to query-only searches); fix would be metro-anchored queries, at quota cost.
- Adzuna keys pending; once added, verify its yield under the now-relaxed (no entry-signal-required) filtering.
- With entry-signal no longer required, some unmarked mid-level roles with no explicit years-required text may pass undetected — this is the known precision trade-off the embeddings/LLM phase is meant to recover, not a bug to patch with regex.
- `role_type` for pre-overhaul hidden rows was assigned from title only; fine in practice.
