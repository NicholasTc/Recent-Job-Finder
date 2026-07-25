"""Local job-finder web app. Run: python app.py — then open http://127.0.0.1:5001"""
import threading
import time
from datetime import datetime

from dotenv import load_dotenv

load_dotenv()

from flask import Flask, jsonify, render_template, request  # noqa: E402

import db  # noqa: E402
from fetchers import fetch_all  # noqa: E402

app = Flask(__name__)


@app.template_filter("timestamp")
def fmt_timestamp(v):
    return datetime.fromtimestamp(int(v)).strftime("%b %d")

REFRESH_COOLDOWN = 30 * 60  # seconds; skip auto-refresh if fresher than this
_refresh_lock = threading.Lock()


def last_refresh():
    return float(db.get_meta("last_refresh", 0) or 0)


def do_refresh():
    with _refresh_lock:
        jobs, statuses = fetch_all()
        new = db.upsert_jobs(jobs)
        db.set_meta("last_refresh", time.time())
        db.set_meta("last_statuses", "\n".join(sorted(statuses)))
        return {"fetched": len(jobs), "new": new, "statuses": sorted(statuses)}


@app.route("/")
def index():
    stale = (time.time() - last_refresh()) > REFRESH_COOLDOWN
    return render_template(
        "index.html",
        jobs=db.all_jobs(),
        stale=stale,
        last_refresh=last_refresh(),
        last_statuses=db.get_meta("last_statuses", ""),
    )


@app.route("/refresh", methods=["POST"])
def refresh():
    force = request.args.get("force") == "1"
    if not force and (time.time() - last_refresh()) < REFRESH_COOLDOWN:
        return jsonify({"skipped": True, "reason": "recently refreshed"})
    return jsonify(do_refresh())


@app.route("/applied/<int:job_id>", methods=["POST"])
def applied(job_id):
    db.set_applied(job_id, request.json.get("applied", True))
    return jsonify({"ok": True})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5001, debug=False)
