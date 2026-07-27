"""SQLite storage. Jobs are only ever added or updated, never deleted."""
import hashlib
import re
import sqlite3
import time
from pathlib import Path

DB_PATH = Path(__file__).parent / "jobs.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dedupe_key TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    company TEXT NOT NULL,
    location TEXT,
    url TEXT NOT NULL,
    source TEXT NOT NULL,
    posted_at INTEGER,
    sponsorship TEXT DEFAULT 'unknown',
    first_seen INTEGER NOT NULL,
    last_seen INTEGER NOT NULL,
    applied INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_jobs_posted ON jobs(posted_at DESC);
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT
);
"""


def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(jobs)")}
    if "role_type" not in cols:
        conn.execute("ALTER TABLE jobs ADD COLUMN role_type TEXT")
    if "hidden" not in cols:
        conn.execute("ALTER TABLE jobs ADD COLUMN hidden INTEGER DEFAULT 0")
    return conn


def _norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def dedupe_key(company, title, location):
    raw = _norm(company) + "|" + _norm(title) + "|" + _norm(location)
    return hashlib.sha1(raw.encode()).hexdigest()


def upsert_jobs(jobs):
    """jobs: list of dicts with title/company/location/url/source/posted_at/sponsorship.
    Returns number of newly inserted rows."""
    now = int(time.time())
    conn = connect()
    new = 0
    with conn:
        for j in jobs:
            key = dedupe_key(j["company"], j["title"], j.get("location"))
            cur = conn.execute(
                """INSERT INTO jobs
                   (dedupe_key, title, company, location, url, source, posted_at,
                    sponsorship, role_type, first_seen, last_seen, hidden)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,0)
                   ON CONFLICT(dedupe_key) DO UPDATE SET
                     last_seen=excluded.last_seen,
                     posted_at=COALESCE(jobs.posted_at, excluded.posted_at),
                     role_type=COALESCE(excluded.role_type, jobs.role_type),
                     hidden=0,
                     sponsorship=CASE WHEN jobs.sponsorship='unknown'
                                      THEN excluded.sponsorship
                                      ELSE jobs.sponsorship END""",
                (key, j["title"], j["company"], j.get("location"), j["url"],
                 j["source"], j.get("posted_at"), j.get("sponsorship", "unknown"),
                 j.get("role_type"), now, now),
            )
            if cur.lastrowid and conn.execute(
                "SELECT first_seen FROM jobs WHERE dedupe_key=?", (key,)
            ).fetchone()["first_seen"] == now:
                new += 1
    conn.close()
    return new


def all_jobs(include_hidden=False):
    conn = connect()
    where = "" if include_hidden else "WHERE hidden=0"
    rows = conn.execute(
        f"SELECT * FROM jobs {where} "
        "ORDER BY posted_at IS NULL, posted_at DESC, first_seen DESC"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def refilter(evaluate_fn):
    """Re-apply the current filter rules to every stored row (title/company/
    location only — descriptions aren't stored). Failing rows are hidden,
    passing rows are unhidden and get their role_type refreshed.
    Returns (kept, hidden) counts."""
    conn = connect()
    kept = hidden = 0
    with conn:
        for r in conn.execute("SELECT id, title, company, location, sponsorship FROM jobs"):
            verdict = evaluate_fn(r["title"], r["company"], r["location"])
            if verdict and r["sponsorship"] != "no":
                conn.execute("UPDATE jobs SET hidden=0, role_type=? WHERE id=?",
                             (verdict[0], r["id"]))
                kept += 1
            else:
                conn.execute("UPDATE jobs SET hidden=1 WHERE id=?", (r["id"],))
                hidden += 1
    conn.close()
    return kept, hidden


def set_applied(job_id, applied):
    conn = connect()
    with conn:
        conn.execute("UPDATE jobs SET applied=? WHERE id=?", (1 if applied else 0, job_id))
    conn.close()


def get_meta(key, default=None):
    conn = connect()
    row = conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    conn.close()
    return row["value"] if row else default


def set_meta(key, value):
    conn = connect()
    with conn:
        conn.execute(
            "INSERT INTO meta (key, value) VALUES (?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, str(value)),
        )
    conn.close()
