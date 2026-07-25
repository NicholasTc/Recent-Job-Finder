"""Fetchers for every job source. Each returns a list of normalized job dicts:
{title, company, location, url, source, posted_at (unix or None), sponsorship}
"""
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import requests

from filters import (classify_sponsorship, is_relevant_title, is_us_location,
                     simplify_sponsorship)

MAX_AGE_DAYS = int(os.environ.get("MAX_AGE_DAYS", "30"))
TIMEOUT = 20
UA = {"User-Agent": "Mozilla/5.0 (job-finder personal tool)"}

COMPANIES = json.loads((Path(__file__).parent / "companies.json").read_text())


def _cutoff():
    return time.time() - MAX_AGE_DAYS * 86400


def _iso_to_unix(s):
    if not s:
        return None
    try:
        return int(datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp())
    except ValueError:
        return None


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
        # Repo is already curated for new-grad, so no entry-signal requirement,
        # but still drop non-SWE and excluded titles.
        if not is_relevant_title(title, require_entry_signal=False):
            continue
        location = "; ".join(j.get("locations") or [])
        if not is_us_location(location):
            continue
        jobs.append({
            "title": title,
            "company": j.get("company_name", ""),
            "location": location,
            "url": j.get("url", ""),
            "source": "SimplifyJobs",
            "posted_at": posted,
            "sponsorship": simplify_sponsorship(j.get("sponsorship")),
        })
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
        if not is_relevant_title(title):
            continue
        location = (j.get("location") or {}).get("name", "")
        if not is_us_location(location):
            continue
        jobs.append({
            "title": title,
            "company": j.get("company_name") or token,
            "location": location,
            "url": j.get("absolute_url", ""),
            "source": "Greenhouse",
            "posted_at": posted,
            "sponsorship": classify_sponsorship(j.get("content", "")),
        })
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
        title = j.get("text", "")
        if not is_relevant_title(title):
            continue
        location = (j.get("categories") or {}).get("location", "") or ""
        if j.get("country") and j["country"] != "US":
            continue
        if not is_us_location(location):
            continue
        jobs.append({
            "title": title,
            "company": token,
            "location": location,
            "url": j.get("hostedUrl", ""),
            "source": "Lever",
            "posted_at": posted,
            "sponsorship": classify_sponsorship(j.get("descriptionPlain", "")),
        })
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
        if not is_relevant_title(title):
            continue
        location = j.get("location") or ""
        if j.get("isRemote") and "remote" not in location.lower():
            location = (location + " (Remote)").strip()
        if not is_us_location(location):
            continue
        jobs.append({
            "title": title,
            "company": token,
            "location": location,
            "url": j.get("jobUrl") or j.get("applyUrl", ""),
            "source": "Ashby",
            "posted_at": posted,
            "sponsorship": classify_sponsorship(j.get("descriptionPlain", "")),
        })
    return jobs


# ----------------------------------------------------------------- Aggregators

JSEARCH_QUERIES = [
    "entry level software engineer",
    "new grad software engineer",
    "junior software developer",
]


def fetch_jsearch():
    key = os.environ.get("RAPIDAPI_KEY")
    if not key:
        raise RuntimeError("RAPIDAPI_KEY not set — skipping JSearch")
    headers = {"X-RapidAPI-Key": key, "X-RapidAPI-Host": "jsearch.p.rapidapi.com"}
    jobs = []
    for q in JSEARCH_QUERIES:
        r = requests.get(
            "https://jsearch.p.rapidapi.com/search",
            params={"query": q, "page": "1", "num_pages": "2",
                    "date_posted": "week", "country": "us"},
            headers=headers, timeout=30)
        r.raise_for_status()
        for j in r.json().get("data", []):
            title = j.get("job_title", "")
            if not is_relevant_title(title):
                continue
            loc_parts = [j.get("job_city"), j.get("job_state")]
            location = ", ".join(p for p in loc_parts if p)
            if j.get("job_is_remote"):
                location = (location + " (Remote)").strip(", ")
            if not location:
                location = "United States"
            jobs.append({
                "title": title,
                "company": j.get("employer_name", ""),
                "location": location,
                "url": j.get("job_apply_link", ""),
                "source": "JSearch",
                "posted_at": j.get("job_posted_at_timestamp"),
                "sponsorship": classify_sponsorship(j.get("job_description", "")),
            })
    return jobs


ADZUNA_QUERIES = ["entry level software engineer", "new grad software engineer"]


def fetch_adzuna():
    app_id = os.environ.get("ADZUNA_APP_ID")
    app_key = os.environ.get("ADZUNA_APP_KEY")
    if not (app_id and app_key):
        raise RuntimeError("ADZUNA_APP_ID/ADZUNA_APP_KEY not set — skipping Adzuna")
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
            if not is_relevant_title(title):
                continue
            location = (j.get("location") or {}).get("display_name", "")
            jobs.append({
                "title": title,
                "company": (j.get("company") or {}).get("display_name", ""),
                "location": location,
                "url": j.get("redirect_url", ""),
                "source": "Adzuna",
                "posted_at": _iso_to_unix(j.get("created")),
                "sponsorship": classify_sponsorship(j.get("description", "")),
            })
    return jobs


# ----------------------------------------------------------------- Orchestrator

def fetch_all():
    """Run every fetcher in parallel. Returns (jobs, statuses) where statuses is
    a list of human-readable per-source results."""
    tasks = {"SimplifyJobs": fetch_simplify,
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
            except Exception as e:
                statuses.append(f"{name}: ERROR — {e}")
    return jobs, statuses
