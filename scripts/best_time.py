#!/usr/bin/env python3
"""
best_time.py — when are jobs posted, and so when should the daily search run?

Reads the jobs the kit already collected (data/runs/*.json, free, no network, no AI) and shows, per country:
  • which weekdays jobs are posted on (and which are so quiet they can be skipped, e.g. Saturday and Sunday)
  • at which hour of the day posts appear (only some sources give an hour, so this part is rougher)
  • a recommended run time and run days, and how sure the answer is
It never looks at when to APPLY.

    python3 scripts/best_time.py                 show the report
    python3 scripts/best_time.py --json          the same as JSON
    python3 scripts/best_time.py --country uae   one country
    python3 scripts/best_time.py --apply         write the recommendation into deploy/kit-daily.timer (and the sort timer)
                                                 via setup.py set-time; then run once: sudo bash scripts/install_timers.sh
"""
import argparse
import collections
import datetime as dt
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
SKIP_RATIO = 0.50        # a weekday with under half of the average Mon-Fri day's postings is skipped
MIN_HOUR_SAMPLES = 150   # posts with a clock time needed before the hour answer is trusted
LOOKBACK_DAYS = 90
RUN_AFTER_PERCENTILE = 0.90   # run once 90% of a day's posts are out (+1 h)


def _json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def tz_for(country, root=ROOT):
    name = (_json(os.path.join(root, "config", "country-timezones.json"), {}) or {}).get(country)
    try:
        from zoneinfo import ZoneInfo
        return (ZoneInfo(name), name) if name else (ZoneInfo("UTC"), "UTC")
    except Exception:
        from zoneinfo import ZoneInfo
        return ZoneInfo("UTC"), "UTC"


def load_jobs(root=ROOT):
    """{country: {url: posted_at}} from every run file; each job counted once."""
    out = collections.defaultdict(dict)
    for f in sorted(glob.glob(os.path.join(root, "data", "runs", "*.json"))):
        d = _json(f)
        jobs = d.get("jobs", []) if isinstance(d, dict) else d
        if not isinstance(jobs, list):
            continue
        country = ((d.get("meta") or {}).get("country") if isinstance(d, dict) else None) or ""
        if not country:
            m = re.search(r"-([a-z][a-z0-9_-]*)\.json$", os.path.basename(f))
            country = m.group(1) if m else ""
        if country in ("boards", "careers", "raw", "apify", ""):
            continue
        for j in jobs:
            if isinstance(j, dict) and j.get("url") and j.get("posted_at"):
                out[country].setdefault(j["url"], str(j["posted_at"]))
    return out


def _parse(p, tz):
    """(date, hour_or_None) in the country's time zone, or None if the value is not a date."""
    p = p.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", p):
        try:
            return dt.date.fromisoformat(p), None
        except ValueError:
            return None
    try:
        t = dt.datetime.fromisoformat(p.replace("Z", "+00:00"))
    except ValueError:
        return None
    if (t.hour, t.minute, t.second) == (0, 0, 0):
        return t.date(), None   # a date stored as midnight: it carries no real time of day
    if t.tzinfo is None:
        return t.date(), t.hour
    t = t.astimezone(tz)
    return t.date(), t.hour


def analyze_country(country, posts, root=ROOT, today=None):
    today = today or dt.date.today()
    tz, tzname = tz_for(country, root)
    dates, hours = [], []
    for p in posts.values():
        r = _parse(p, tz)
        if not r or r[0] > today or (today - r[0]).days > LOOKBACK_DAYS:
            continue
        dates.append(r[0])
        if r[1] is not None:
            hours.append(r[1])
    if not dates:
        return {"country": country, "timezone": tzname, "jobs": 0, "enough": False}
    first, last = min(dates), max(dates)
    span = [first + dt.timedelta(n) for n in range((last - first).days + 1)]
    per_day = collections.Counter(d.weekday() for d in dates)
    occurrences = collections.Counter(d.weekday() for d in span)
    rate = {i: per_day[i] / occurrences[i] for i in range(7) if occurrences[i]}   # jobs per such day
    busy = [rate[i] for i in range(5) if i in rate]
    base = sum(busy) / len(busy) if busy else 0
    skip = [i for i in rate if base and rate[i] < SKIP_RATIO * base]
    hist = collections.Counter(hours)
    hour_info = None
    if len(hours) >= MIN_HOUR_SAMPLES:
        total, run, p90 = len(hours), 0, 23
        for h in range(24):
            run += hist[h]
            if run / total >= RUN_AFTER_PERCENTILE:
                p90 = h
                break
        hour_info = {"samples": total, "peak_hour": max(range(24), key=lambda h: hist[h]),
                     "p90_hour": p90, "run_at_hour": (p90 + 1) % 24,
                     "histogram": [hist[h] for h in range(24)]}
    days_seen = len(span)
    n_hours = len(hours)
    confidence = ("high" if days_seen >= 28 and n_hours >= 1000 else
                  "medium" if days_seen >= 14 and n_hours >= MIN_HOUR_SAMPLES else "low")
    return {"country": country, "timezone": tzname, "jobs": len(dates), "days_covered": days_seen,
            "first": first.isoformat(), "last": last.isoformat(),
            "per_weekday": {DAYS[i]: round(rate.get(i, 0), 1) for i in range(7)},
            "skip_days": [DAYS[i] for i in sorted(skip)], "hour": hour_info,
            "confidence": confidence, "enough": days_seen >= 5 and len(dates) >= 50}


def days_expression(skip):
    keep = [d for d in DAYS if d not in skip]
    if keep == DAYS:
        return "*-*-*"
    if keep == DAYS[:5]:
        return "Mon..Fri"
    return ",".join(keep)


def current_schedule(root=ROOT):
    """(OnCalendar text, time zone) of the installed-in-repo daily timer, or ('', '')."""
    try:
        text = open(os.path.join(root, "deploy", "kit-daily.timer"), encoding="utf-8").read()
    except OSError:
        return "", ""
    m = re.search(r"^OnCalendar=(.+)$", text, re.M)
    cal = m.group(1).strip() if m else ""
    z = re.search(r"\s(\w+/[\w+-]+)\s*$", cal)
    return cal, (z.group(1) if z else "")


def recommend(info, root=ROOT):
    """Turn one country's analysis into a schedule: run days, run time in the schedule's time zone, and why."""
    cal, sched_tz = current_schedule(root)
    if not sched_tz:
        import setup
        sched_tz = setup.home_tz()
    out = {"days": days_expression(info.get("skip_days", [])), "tz": sched_tz, "time": None, "reasons": []}
    if not info.get("enough"):
        out["reasons"].append("Not enough collected jobs yet: keep the current schedule.")
        return out
    if info["skip_days"]:
        out["reasons"].append("Skip %s: far fewer jobs are posted then. The search looks back 7 days, so nothing is lost."
                              % ", ".join(info["skip_days"]))
    else:
        out["reasons"].append("Jobs are posted on every weekday: run every day.")
    h = info.get("hour")
    if h:
        from zoneinfo import ZoneInfo
        ctz = ZoneInfo(info["timezone"])
        local = dt.datetime.combine(dt.date.today(), dt.time(h["run_at_hour"]), tzinfo=ctz)
        there = local.astimezone(ZoneInfo(sched_tz))
        out["time"] = there.strftime("%H:%M")
        out["reasons"].append("90%% of posts with a clock time are out by %02d:00 %s, so search at %02d:00 there (%s %s)."
                              % (h["p90_hour"], info["timezone"], h["run_at_hour"], out["time"], sched_tz))
    else:
        out["reasons"].append("Too few posts carry a clock time to pick an hour: keep the current time.")
    return out


def analyze(root=ROOT, country=None, today=None):
    jobs = load_jobs(root)
    names = [country] if country else sorted(jobs, key=lambda c: -len(jobs[c]))
    res = []
    for c in names:
        info = analyze_country(c, jobs.get(c, {}), root, today)
        info["recommendation"] = recommend(info, root)
        res.append(info)
    return res


def render(results):
    lines = []
    if not results:
        return "No collected jobs found yet (data/runs/). Run a daily search first, then try again."
    for r in results:
        lines.append("== %s  (%d jobs with a posting date, time zone %s)" % (r["country"].upper(), r["jobs"], r["timezone"]))
        if not r.get("enough"):
            lines.append("   Not enough data yet to say anything reliable.")
            lines.append("")
            continue
        lines.append("   Data: %s to %s (%d days). Confidence: %s." % (r["first"], r["last"], r["days_covered"], r["confidence"].upper()))
        top = max(r["per_weekday"].values()) or 1
        lines.append("   Jobs posted per weekday (average per day):")
        for d in DAYS:
            v = r["per_weekday"][d]
            lines.append("     %s %6.1f  %s%s" % (d, v, "#" * int(round(24 * v / top)), "   <- skip" if d in r["skip_days"] else ""))
        h = r.get("hour")
        if h:
            lines.append("   Hour of day (%d posts have a clock time; busiest hour %02d:00 %s):" % (h["samples"], h["peak_hour"], r["timezone"]))
            top_h = max(h["histogram"]) or 1
            for hh in range(24):
                if h["histogram"][hh]:
                    lines.append("     %02d:00 %5d  %s" % (hh, h["histogram"][hh], "#" * int(round(24 * h["histogram"][hh] / top_h))))
        else:
            lines.append("   Hour of day: too few posts carry a clock time (only some sites give one).")
        rec = r["recommendation"]
        lines.append("   Recommended: %s%s %s" % ("every day" if rec["days"] == "*-*-*" else rec["days"],
                                                  (" at " + rec["time"]) if rec["time"] else "", rec["tz"]))
        for why in rec["reasons"]:
            lines.append("   - " + why)
        lines.append("")
    lines.append("This is based only on the jobs collected so far. It gets better every week. Applying time was not looked at.")
    return "\n".join(lines)


def apply(root=ROOT, country=None):
    """Write the recommendation for one country (the profile's default_country) into deploy/*.timer."""
    import common as C
    import setup
    country = country or C.profile_value("default_country") or "singapore"
    res = analyze(root, country)
    if not res:
        return False, "No data for %s." % country
    rec = res[0]["recommendation"]
    cal, tz = current_schedule(root)
    m = re.search(r"(\d\d):(\d\d)", cal)
    time_ = rec["time"] or (m.group(0) if m else "07:00")
    if not res[0].get("enough"):
        return False, "Not enough data for %s yet; the schedule was not changed." % country
    daily, sort = setup.set_time(time_, rec["tz"], deploy=os.path.join(root, "deploy"), days=rec["days"])
    return True, ("Saved in deploy/: daily run %s, nightly sort %s.\nThis is not active yet. Run once on the server: "
                  "sudo bash scripts/install_timers.sh" % (daily, sort))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--country")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args(argv)
    if a.apply:
        ok, msg = apply(ROOT, a.country)
        print(msg)
        return 0 if ok else 1
    res = analyze(ROOT, a.country)
    print(json.dumps(res, indent=1) if a.json else render(res))
    return 0


if __name__ == "__main__":
    sys.exit(main())
