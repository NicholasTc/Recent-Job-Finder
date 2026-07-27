"""Fetchers for every job source. Each returns a list of normalized job dicts:
{title, company, location, url, source, posted_at (unix or None), sponsorship,
 role_type}

All gatekeeping goes through filters.evaluate(). require_entry_signal=False
everywhere (2026-07-26): most company boards don't label seniority in titles
at all (e.g. Cohere posts "Software Engineer, Data Infrastructure" with no
level marker), so requiring positive entry-level evidence was rejecting almost
everything from direct ATS boards. We now rely on SENIORITY_EXCLUDE (explicit
senior/staff/level-2+ markers) plus the description-based years-required
check to catch mid/senior roles instead. Verified this trades ~0 extra false
positives per spot-check for +57 real jobs across Greenhouse/Ashby/Lever.
"""
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

import requests

from filters import evaluate

MAX_AGE_DAYS = int(os.environ.get("MAX_AGE_DAYS", "30"))
TIMEOUT = 20
UA = {"User-Agent": "Mozilla/5.0 (job-finder personal tool)"}

COMPANIES = json.loads((Path(__file__).parent / "companies.json").read_text())


class SkipSource(Exception):
    """Source intentionally not fetched (e.g. API key not configured)."""


def _cutoff():
    return time.time() - MAX_AGE_DAYS * 86400


def _iso_to_unix(s):
    if not s:
        return None
    try:
        return int(datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp())
    except ValueError:
        return None


def _make_job(title, company, location, url, source, posted_at, verdict):
    role_type, sponsorship = verdict
    return {"title": title, "company": company, "location": location,
            "url": url, "source": source, "posted_at": posted_at,
            "sponsorship": sponsorship, "role_type": role_type}


# ---------------------------------------------------------------- SimplifyJobs

SIMPLIFY_URL = ("https://raw.githubusercontent.com/SimplifyJobs/"
                "New-Grad-Positions/dev/.github/scripts/listings.json")


def fetch_simplify():
    data = requests.get(SIMPLIFY_URL, timeout=60, headers=UA).json()
    cutoff = _cutoff()
    jobs = []
    for j in data:
        if not (j.get("active") and j.get("is_visible")):
            continue
        posted = j.get("date_posted") or 0
        if posted < cutoff:
            continue
        title = j.get("title", "")
        company = j.get("company_name", "")
        location = "; ".join(j.get("locations") or [])
        verdict = evaluate(title, company, location,
                           sponsorship_tag=j.get("sponsorship"))
        if verdict:
            jobs.append(_make_job(title, company, location, j.get("url", ""),
                                  "SimplifyJobs", posted, verdict))
    return jobs


# ------------------------------------------------------------------ vanshb03

# Same tooling lineage as SimplifyJobs (identical listings.json schema), run by
# a different maintainer/community — verified 2026-07-26 to have ~1,089 URLs
# not present in SimplifyJobs' feed, so it's a near-free coverage expansion.
# Repo has been renamed before (New-Grad-2026 -> New-Grad-2027); GitHub's raw
# URL 301-redirects old names, but if this ever hard-404s, check
# https://github.com/vanshb03 for the current year's repo name.
VANSH_URL = ("https://raw.githubusercontent.com/vanshb03/New-Grad-2027/"
             "dev/.github/scripts/listings.json")


def fetch_vansh():
    data = requests.get(VANSH_URL, timeout=60, headers=UA).json()
    cutoff = _cutoff()
    jobs = []
    for j in data:
        if not (j.get("active") and j.get("is_visible")):
            continue
        posted = j.get("date_posted") or 0
        if posted < cutoff:
            continue
        title = j.get("title", "")
        company = j.get("company_name", "")
        location = "; ".join(j.get("locations") or [])
        verdict = evaluate(title, company, location,
                           sponsorship_tag=j.get("sponsorship"))
        if verdict:
            jobs.append(_make_job(title, company, location, j.get("url", ""),
                                  "NewGrad2027", posted, verdict))
    return jobs


# ------------------------------------------------------------------ ATS boards

def fetch_greenhouse_board(token):
    r = requests.get(
        f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true",
        timeout=TIMEOUT, headers=UA)
    r.raise_for_status()
    cutoff = _cutoff()
    jobs = []
    for j in r.json().get("jobs", []):
        posted = _iso_to_unix(j.get("first_published") or j.get("updated_at"))
        if posted and posted < cutoff:
            continue
        title = j.get("title", "")
        company = j.get("company_name") or token
        location = (j.get("location") or {}).get("name", "")
        verdict = evaluate(title, company, location,
                           description=j.get("content", ""),
                           require_entry_signal=False)
        if verdict:
            jobs.append(_make_job(title, company, location,
                                  j.get("absolute_url", ""),
                                  "Greenhouse", posted, verdict))
    return jobs


def fetch_lever_board(token):
    r = requests.get(f"https://api.lever.co/v0/postings/{token}?mode=json",
                     timeout=TIMEOUT, headers=UA)
    r.raise_for_status()
    cutoff = _cutoff()
    jobs = []
    for j in r.json():
        posted = j.get("createdAt")
        posted = int(posted / 1000) if posted else None
        if posted and posted < cutoff:
            continue
        if j.get("country") and j["country"] != "US":
            continue
        title = j.get("text", "")
        location = (j.get("categories") or {}).get("location", "") or ""
        verdict = evaluate(title, token, location,
                           description=j.get("descriptionPlain", ""),
                           require_entry_signal=False)
        if verdict:
            jobs.append(_make_job(title, token, location,
                                  j.get("hostedUrl", ""),
                                  "Lever", posted, verdict))
    return jobs


def fetch_ashby_board(token):
    r = requests.get(f"https://api.ashbyhq.com/posting-api/job-board/{token}",
                     timeout=TIMEOUT, headers=UA)
    r.raise_for_status()
    cutoff = _cutoff()
    jobs = []
    for j in r.json().get("jobs", []):
        if not j.get("isListed", True):
            continue
        posted = _iso_to_unix(j.get("publishedAt"))
        if posted and posted < cutoff:
            continue
        title = j.get("title", "")
        location = j.get("location") or ""
        if j.get("isRemote") and "remote" not in location.lower():
            location = (location + " (Remote)").strip()
        verdict = evaluate(title, token, location,
                           description=j.get("descriptionPlain", ""),
                           require_entry_signal=False)
        if verdict:
            jobs.append(_make_job(title, token, location,
                                  j.get("jobUrl") or j.get("applyUrl", ""),
                                  "Ashby", posted, verdict))
    return jobs


# ----------------------------------------------------------------- Aggregators

JSEARCH_QUERIES = [
    "entry level software engineer",
    "new grad software engineer",
    "junior full stack developer",
]
JSEARCH_PAGES_PER_QUERY = 2  # each page is one request against the monthly quota


def fetch_jsearch():
    key = os.environ.get("RAPIDAPI_KEY")
    if not key:
        raise SkipSource("RAPIDAPI_KEY not set")
    headers = {"X-RapidAPI-Key": key, "X-RapidAPI-Host": "jsearch.p.rapidapi.com"}
    raw = []
    for q in JSEARCH_QUERIES:
        cursor = None
        for _ in range(JSEARCH_PAGES_PER_QUERY):
            params = {"query": q, "date_posted": "week", "country": "us"}
            if cursor:
                params["cursor"] = cursor
            r = requests.get("https://jsearch.p.rapidapi.com/search-v2",
                             params=params, headers=headers, timeout=30)
            r.raise_for_status()
            data = r.json().get("data") or {}
            raw.extend(data.get("jobs") or [])
            cursor = data.get("cursor")
            if not cursor:
                break
    jobs = []
    for j in raw:
        title = j.get("job_title", "")
        company = j.get("employer_name", "")
        loc_parts = [j.get("job_city"), j.get("job_state")]
        location = ", ".join(p for p in loc_parts if p)
        if j.get("job_is_remote"):
            location = (location + " (Remote)").strip(", ")
        if not location:
            location = "United States"
        verdict = evaluate(title, company, location,
                           description=j.get("job_description", ""),
                           require_entry_signal=False)
        if verdict:
            jobs.append(_make_job(title, company, location,
                                  j.get("job_apply_link", ""),
                                  "JSearch", j.get("job_posted_at_timestamp"),
                                  verdict))
    return jobs


ADZUNA_QUERIES = ["entry level software engineer", "new grad software engineer"]


def fetch_adzuna():
    app_id = os.environ.get("ADZUNA_APP_ID")
    app_key = os.environ.get("ADZUNA_APP_KEY")
    if not (app_id and app_key):
        raise SkipSource("ADZUNA_APP_ID/ADZUNA_APP_KEY not set")
    jobs = []
    for q in ADZUNA_QUERIES:
        r = requests.get(
            "https://api.adzuna.com/v1/api/jobs/us/search/1",
            params={"app_id": app_id, "app_key": app_key,
                    "results_per_page": 50, "what": q,
                    "max_days_old": MAX_AGE_DAYS, "sort_by": "date"},
            timeout=30)
        r.raise_for_status()
        for j in r.json().get("results", []):
            title = j.get("title", "").replace("<strong>", "").replace("</strong>", "")
            company = (j.get("company") or {}).get("display_name", "")
            location = (j.get("location") or {}).get("display_name", "")
            verdict = evaluate(title, company, location,
                               description=j.get("description", ""),
                               require_entry_signal=False)
            if verdict:
                jobs.append(_make_job(title, company, location,
                                      j.get("redirect_url", ""),
                                      "Adzuna", _iso_to_unix(j.get("created")),
                                      verdict))
    return jobs


# ----------------------------------------------------------------- Orchestrator

def fetch_all():
    """Run every fetcher in parallel. Returns (jobs, statuses) where statuses is
    a list of human-readable per-source results."""
    tasks = {"SimplifyJobs": fetch_simplify,
             "NewGrad2027": fetch_vansh,
             "JSearch": fetch_jsearch,
             "Adzuna": fetch_adzuna}
    for token in COMPANIES.get("greenhouse", []):
        tasks[f"Greenhouse:{token}"] = lambda t=token: fetch_greenhouse_board(t)
    for token in COMPANIES.get("lever", []):
        tasks[f"Lever:{token}"] = lambda t=token: fetch_lever_board(t)
    for token in COMPANIES.get("ashby", []):
        tasks[f"Ashby:{token}"] = lambda t=token: fetch_ashby_board(t)

    jobs, statuses = [], []
    with ThreadPoolExecutor(max_workers=12) as pool:
        futures = {pool.submit(fn): name for name, fn in tasks.items()}
        for fut in as_completed(futures):
            name = futures[fut]
            try:
                result = fut.result()
                jobs.extend(result)
                statuses.append(f"{name}: {len(result)} jobs")
            except SkipSource as e:
                statuses.append(f"{name}: skipped ({e})")
            except Exception as e:
                statuses.append(f"{name}: ERROR — {e}")
    return jobs, statuses
