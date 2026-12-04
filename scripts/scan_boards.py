#!/usr/bin/env python3
"""
scan_boards.py — free job-board feeds (no Apify, no cost, no login).

Sources (7): RemoteOK, Remotive, Arbeitnow (Europe/Germany, visa-sponsorship friendly), Himalayas,
             Jobicy, WeWorkRemotely (RSS), Hacker News "Who is hiring" (monthly thread).

    python scripts/scan_boards.py --country germany          # Arbeitnow + remote boards, filtered
    python scripts/scan_boards.py --country uae --days 7
    python scripts/scan_boards.py --only arbeitnow,remotive
    python scripts/scan_boards.py --list

Remote jobs are kept (they count for every country) unless you pass --no-remote.
Output: data/runs/<date>-boards-<country>.json  (same job shape as the other scanners)
"""
import argparse
import datetime as dt
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402
import ats_extra as X  # noqa: E402

FETCH = C.http  # replaced in tests


def _job(title, company, location, url, posted, desc="", job_type="", source="", salary=""):
    j = X._job(title, company, location, url, posted, desc, job_type, source)
    j["salary_text"] = C.clean_text(salary, 200)
    return j


def read_remoteok(kw):
    data = json.loads(FETCH("https://remoteok.com/api"))
    for j in data:
        if not isinstance(j, dict) or not j.get("position"):
            continue
        sal = f"{j['salary_min']}-{j['salary_max']} USD" if j.get("salary_min") else ""
        yield _job(j["position"], j.get("company"), (j.get("location") or "") + " / Remote", j.get("url"),
                   C.parse_date(j.get("date")), j.get("description"), "", "board:remoteok", sal)


def read_remotive(kw):
    for term in (kw or [""])[:4]:
        data = json.loads(FETCH(f"https://remotive.com/api/remote-jobs?search={urllib.parse.quote(term)}"))
        for j in data.get("jobs", []):
            yield _job(j.get("title"), j.get("company_name"), (j.get("candidate_required_location") or "") + " / Remote",
                       j.get("url"), C.parse_date(j.get("publication_date")), j.get("description"),
                       j.get("job_type", ""), "board:remotive", j.get("salary", ""))


def read_arbeitnow(kw):
    for page in (1, 2, 3):
        data = json.loads(FETCH(f"https://www.arbeitnow.com/api/job-board-api?page={page}"))
        for j in data.get("data", []):
            loc = j.get("location") or ""
            if j.get("remote"):
                loc += " / Remote"
            yield _job(j.get("title"), j.get("company_name"), loc, j.get("url"), X._epoch(j.get("created_at")),
                       j.get("description"), ", ".join(j.get("job_types") or []), "board:arbeitnow")
        if not data.get("data"):
            break


def read_himalayas(kw):
    for off in (0, 20, 40):
        data = json.loads(FETCH(f"https://himalayas.app/jobs/api?limit=20&offset={off}"))
        for j in data.get("jobs", []):
            loc = ", ".join(j.get("locationRestrictions") or []) or "Worldwide"
            sal = f"{j.get('minSalary')}-{j.get('maxSalary')} {j.get('currency', '')}" if j.get("minSalary") else ""
            yield _job(j.get("title"), j.get("companyName"), loc + " / Remote",
                       j.get("applicationLink") or j.get("guid"), X._epoch(j.get("pubDate")),
                       j.get("description") or j.get("excerpt"), j.get("employmentType", ""), "board:himalayas", sal)
        if not data.get("jobs"):
            break


def read_jobicy(kw):
    data = json.loads(FETCH("https://jobicy.com/api/v2/remote-jobs?count=50&tag=ai"))
    for j in data.get("jobs", []):
        t = j.get("jobType")
        yield _job(j.get("jobTitle"), j.get("companyName"), (j.get("jobGeo") or "") + " / Remote", j.get("url"),
                   C.parse_date(j.get("pubDate")), j.get("jobDescription"), ", ".join(t) if isinstance(t, list) else t,
                   "board:jobicy")


def read_weworkremotely(kw):
    root = ET.fromstring(FETCH("https://weworkremotely.com/categories/remote-programming-jobs.rss"))
    for item in root.iter("item"):
        title = item.findtext("title") or ""
        company, _, role = title.partition(": ")
        yield _job(role or title, company if role else "", (item.findtext("region") or "Anywhere") + " / Remote",
                   item.findtext("link"), C.parse_date(item.findtext("pubDate")), item.findtext("description"),
                   "", "board:weworkremotely")


def read_hn(kw):
    """Latest monthly 'Ask HN: Who is hiring?' thread; each top-level comment is one company post."""
    hits = json.loads(FETCH("https://hn.algolia.com/api/v1/search_by_date?tags=story,author_whoishiring&hitsPerPage=5"))
    story = next((h for h in hits.get("hits", []) if "who is hiring" in (h.get("title") or "").lower()), None)
    if not story:
        return
    data = json.loads(FETCH(f"https://hn.algolia.com/api/v1/search?tags=comment,story_{story['objectID']}&hitsPerPage=1000"))
    for h in data.get("hits", []):
        text = C.clean_text(h.get("comment_text"), 4000)
        if not text or h.get("parent_id") != int(story["objectID"]):
            continue
        head = text.split("|")
        company = head[0].strip()[:80]
        title = next((p.strip() for p in head[1:] if re.search(r"engineer|developer|scientist|ml|ai", p, re.I)),
                     head[1].strip() if len(head) > 1 else "See post")
        loc = next((p.strip() for p in head[1:] if re.search(r"remote|onsite|hybrid|london|berlin|singapore|"
                                                            r"dubai|toronto|new york|sf|bangalore", p, re.I)), "")
        yield _job(title, company, loc, f"https://news.ycombinator.com/item?id={h['objectID']}",
                   C.parse_date(h.get("created_at")), text, "", "board:hn-whoishiring")


BOARDS = {"remoteok": read_remoteok, "remotive": read_remotive, "arbeitnow": read_arbeitnow,
          "himalayas": read_himalayas, "jobicy": read_jobicy, "weworkremotely": read_weworkremotely,
          "hn": read_hn}


def scan(sources, days, roles, keywords, loc_words, allow_remote=True):
    cutoff = dt.date.today() - dt.timedelta(days=days) if days else None
    seen = C.tracker_urls()
    kept, status = [], {}
    counts = {"fetched": 0, "wrong_role": 0, "wrong_location": 0, "too_old": 0, "seen": 0}
    for name in sources:
        n = 0
        try:
            for j in BOARDS[name](roles):
                counts["fetched"] += 1
                if not C.title_matches(j["title"], roles, keywords):
                    counts["wrong_role"] += 1
                elif not C.location_matches(j["location"], loc_words, allow_remote):
                    counts["wrong_location"] += 1
                elif cutoff and j["posted_at"] and C.parse_date(j["posted_at"]) < cutoff:
                    counts["too_old"] += 1
                elif j["url"] in seen or any(k["url"] == j["url"] for k in kept):
                    counts["seen"] += 1
                else:
                    j["posted_at"] = j["posted_at"] or "unknown"
                    kept.append(j)
                    n += 1
            status[name] = f"ok ({n} matching)"
        except (urllib.error.URLError, TimeoutError, ValueError, ET.ParseError, KeyError) as e:
            status[name] = f"failed ({e})"
        print(f"  {name:<16} {status[name]}")
    return kept, status, counts


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--country", default="")
    ap.add_argument("--days", type=int)
    ap.add_argument("--only", help="comma list, e.g. arbeitnow,remotive")
    ap.add_argument("--no-remote", action="store_true", help="drop remote jobs")
    ap.add_argument("--all-locations", action="store_true")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--no-more", action="store_true", help="skip the country job sites in boards_more.py")
    ap.add_argument("--roles-file", help="JSON file with {roles, keywords} union for shared multi-user collection")
    ap.add_argument("--out-dir", help="output directory for run JSON (default: data/runs or RUNS_DIR)")
    a = ap.parse_args()
    if a.out_dir:
        os.environ["RUNS_DIR"] = a.out_dir
    if a.list:
        print("\n".join(BOARDS))
        return
    sources = [s.strip() for s in a.only.split(",")] if a.only else list(BOARDS)
    bad = [s for s in sources if s not in BOARDS]
    if bad:
        sys.exit(f"Unknown board(s): {', '.join(bad)}. Use --list.")
    country = a.country.lower()
    cfg = C.json_block(C.path("countries", f"{country}.md")) if country and os.path.exists(
        C.path("countries", f"{country}.md")) else {}
    days = a.days if a.days is not None else (C.window_days(cfg) if cfg else 7)
    loc_words = [] if a.all_locations else cfg.get("location_keywords", [])
    roles, keywords = C.target_roles(), C.title_keywords()
    if a.roles_file and os.path.exists(a.roles_file):
        with open(a.roles_file, encoding="utf-8") as f:
            rf = json.load(f)
        roles = rf.get("roles") or roles
        keywords = rf.get("keywords") if rf.get("keywords") is not None else keywords
    print(f"Job boards · {country or 'any country'} · last {days} day(s)")
    jobs, status, counts = scan(sources, days, roles, keywords, loc_words, not a.no_remote)
    if not a.only and not a.no_more:
        # country job sites + extra remote feeds (scripts/boards_more.py)
        try:  # a crash in the extra sites must never lose the boards already read above
            import boards_more as M
            more, more_status, more_counts = M.run(country, roles, keywords, loc_words, days,
                                                  allow_remote=not a.no_remote)
        except Exception as e:  # noqa: BLE001
            more, more_status, more_counts = [], {"boards_more": f"failed ({type(e).__name__}: {e})"}, {}
            print(f"  {'boards_more':<16} {more_status['boards_more']}")
        have = {j["url"] for j in jobs}
        for j in more:
            if j["url"] not in have:
                jobs.append(j)
                have.add(j["url"])
            else:
                more_counts["seen"] = more_counts.get("seen", 0) + 1
        status.update(more_status)
        for k, v in more_counts.items():
            counts[k] = counts.get(k, 0) + v
    out = C.save_run(f"{C.run_date().isoformat()}-boards-{country or 'any'}.json",
                     {"country": country, "date": C.run_date().isoformat(), "window_days": days,
                      "boards": status, **counts, "kept": len(jobs), "cost_usd": 0}, jobs)
    print(f"Kept {len(jobs)} of {counts['fetched']} → {out}")
    if status and all("failed" in v for v in status.values()):
        sys.exit(3)  # every board failed → likely no network; lets run_daily.sh flag it


if __name__ == "__main__":
    main()
