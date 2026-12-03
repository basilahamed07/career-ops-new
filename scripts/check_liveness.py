#!/usr/bin/env python3
"""
check_liveness.py — is this job posting still open? (run before a deep check or an application)

    python scripts/check_liveness.py <url> [<url> ...]
    python scripts/check_liveness.py --tracker          # every tracker row with status new/shortlisted

Verdicts:
    active        posting page loads and looks like a real job
    closed        404/410, "no longer accepting applications", or the ATS API no longer lists it
    redirected    sent to a generic careers/search page (usually closed)
    unknown       couldn't tell (blocked, JavaScript-only page, network error) — check by hand

Greenhouse, Lever and Ashby links are checked through their public APIs (more reliable than the page).
"""
import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

CLOSED_PHRASES = [
    "no longer accepting applications", "this job is no longer available", "position has been filled",
    "job has expired", "this job has expired", "posting has closed", "no longer open", "job not found",
    "this position is closed", "the job you are looking for", "page not found", "role has been filled",
    "stelle ist nicht mehr verfügbar", "diese stelle wurde bereits besetzt", "nicht mehr verfügbar",
]
ACTIVE_HINTS = ["apply", "bewerben", "responsibilities", "requirements", "qualifications", "what you'll do",
                "about the role", "job description", "aufgaben", "profil"]


def get(url):
    """Return (status, final_url, body). Replaced in tests."""
    req = urllib.request.Request(url, headers={"User-Agent": C.UA, "Accept": "text/html,application/json"})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.status, r.geturl(), r.read(400_000).decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, url, ""


def api_check(url):
    """Ask the ATS API directly. Returns a verdict or None when not an API-checkable link."""
    m = re.match(r"https?://(?:job-boards|boards)(?:\.eu)?\.greenhouse\.io/([\w-]+)/jobs/(\d+)", url)
    if m:
        status, _, _ = get(f"https://boards-api.greenhouse.io/v1/boards/{m.group(1)}/jobs/{m.group(2)}")
        return ("active", "greenhouse API lists it") if status == 200 else \
               ("closed", f"greenhouse API returned {status}") if status in (404, 410) else None
    m = re.match(r"https?://jobs\.((?:eu\.)?lever\.co)/([\w.-]+)/([0-9a-f-]{36})", url)
    if m:
        status, _, _ = get(f"https://api.{m.group(1)}/v0/postings/{m.group(2)}/{m.group(3)}")
        return ("active", "lever API lists it") if status == 200 else \
               ("closed", f"lever API returned {status}") if status in (404, 410) else None
    m = re.match(r"https?://jobs\.ashbyhq\.com/([\w.%-]+)/([0-9a-f-]{36})", url)
    if m:
        status, _, body = get(f"https://api.ashbyhq.com/posting-api/job-board/{m.group(1)}")
        if status == 200:
            try:
                ids = {j.get("id") for j in json.loads(body).get("jobs", []) if j.get("isListed", True)}
            except ValueError:
                return None
            return ("active", "ashby board lists it") if m.group(2) in ids else ("closed", "not on the ashby board")
    return None


def classify(url):
    try:
        api = api_check(url)
        if api:
            return {"url": url, "verdict": api[0], "why": api[1]}
        status, final, body = get(url)
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return {"url": url, "verdict": "unknown", "why": f"network: {e}"}
    if status in (404, 410):
        return {"url": url, "verdict": "closed", "why": f"HTTP {status}"}
    if status in (401, 403, 429) or status >= 500:
        return {"url": url, "verdict": "unknown", "why": f"HTTP {status} (blocked or down) — check by hand"}
    text = C.clean_text(body).lower()
    hit = next((p for p in CLOSED_PHRASES if p in text), None)
    if hit:
        return {"url": url, "verdict": "closed", "why": f'page says "{hit}"'}
    if final.rstrip("/") != url.rstrip("/"):
        tail = final.rstrip("/").rsplit("/", 1)[-1].lower()
        if tail in {"jobs", "careers", "career", "search", "openings", "positions", "stellenangebote"} or "search" in final:
            return {"url": url, "verdict": "redirected", "why": f"sent to {final}"}
    if len(text) < 400:
        return {"url": url, "verdict": "unknown", "why": "page has almost no text (JavaScript-only?) — check by hand"}
    if any(h in text for h in ACTIVE_HINTS):
        return {"url": url, "verdict": "active", "why": "job page with apply/requirements text"}
    return {"url": url, "verdict": "unknown", "why": "no clear job content — check by hand"}


def tracker_rows():
    import tracker
    return [r["url"] for r in tracker.load()
            if r["status"] in ("new", "shortlisted", "evaluated", "ready") and r["url"].startswith("http")]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("urls", nargs="*")
    ap.add_argument("--tracker", action="store_true", help="check tracker rows with status new/shortlisted")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    urls = list(a.urls) + (tracker_rows() if a.tracker else [])
    if not urls:
        sys.exit("Give one or more URLs, or --tracker.")
    results = [classify(u) for u in urls]
    if a.json:
        print(json.dumps(results, indent=1))
        return
    icons = {"active": "✅", "closed": "⛔", "redirected": "↪️", "unknown": "❔"}
    for r in results:
        print(f"{icons[r['verdict']]} {r['verdict']:<10} {r['url']}\n             {r['why']}")


if __name__ == "__main__":
    main()
