#!/usr/bin/env python3
"""setup.py — one-time setup helpers, so the kit then runs by itself every day.

    python3 scripts/setup.py sources [--country X]      what sources exist (free / paid) and the current choice
    python3 scripts/setup.py suggest-time [--tz Area/City]   a good daily time (report ready by 08:00 your time)
    python3 scripts/setup.py set-time HH:MM --tz Area/City   write the daily time into deploy/*.timer
    python3 scripts/setup.py show-time                   the time in deploy/ and the time installed on this server
    python3 scripts/setup.py check                       is everything ready to run automatically every day?
    python3 scripts/setup.py init                        new user: create your private files from the examples
    python3 scripts/setup.py state                       NEW USER / SET UP NOT FINISHED / READY (any AI agent runs this first)

Standard library only. Never reads .env (only checks that it exists).
"""
import argparse
import datetime as dt
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import common as C  # noqa: E402

DEPLOY = ROOT / "deploy"
SYSTEMD = pathlib.Path("/etc/systemd/system")
RUN_HOURS = 3          # a full daily run (whole company list + AI) takes about this long
READY_BY = 8           # the report should be ready by 08:00 the user's time
SORT_GAP_HOURS = 5     # the nightly company sort starts this many hours before the daily run

# where the user lives → time zone (first entry of work_authorization.authorized_in)
TZ_BY_COUNTRY = {
    "india": "Asia/Kolkata", "singapore": "Asia/Singapore", "uae": "Asia/Dubai", "saudi": "Asia/Riyadh",
    "germany": "Europe/Berlin", "uk": "Europe/London", "ireland": "Europe/Dublin", "france": "Europe/Paris",
    "spain": "Europe/Madrid", "portugal": "Europe/Lisbon", "italy": "Europe/Rome", "netherlands": "Europe/Amsterdam",
    "luxembourg": "Europe/Luxembourg", "switzerland": "Europe/Zurich", "sweden": "Europe/Stockholm",
    "poland": "Europe/Warsaw", "usa": "America/New_York", "canada": "America/Toronto",
    "australia": "Australia/Sydney", "japan": "Asia/Tokyo",
}

FREE_NOTE = {
    "careers": "company career pages (the big company list, sorted by country every night)",
    "boards": "local job sites",
    "remote": "remote-job feeds (4dayweek, Working Nomads, NoDesk + RemoteOK, Remotive, Arbeitnow, Himalayas, Jobicy, WeWorkRemotely, HN)",
}


# ── profile helpers ─────────────────────────────────────────────────────
def _list_value(dotted):
    raw = C.profile_value(dotted) or ""
    return [x.strip().strip("'\"").lower() for x in raw.strip("[]").split(",") if x.strip().strip("'\"")]


def sources_mode():
    """'full' (free + paid Apify), 'free', or 'invalid' (a typo — the daily run then uses free only and alerts)."""
    v = (C.profile_value("sources") or "full").strip().lower()
    return v if v in ("full", "free") else "invalid"


def home_tz():
    home = (_list_value("work_authorization.authorized_in") or [""])[0]
    return TZ_BY_COUNTRY.get(home, "Asia/Kolkata")


def countries():
    c = C.profile_value("default_country") or "singapore"
    return [c.strip().lower()]


# ── sources ─────────────────────────────────────────────────────────────
def _registry_count(country):
    f = ROOT / "data/registry/by-country" / f"{country}.txt"
    try:
        return sum(1 for line in f.read_text().splitlines() if line.strip())
    except OSError:
        return 0


def sources_info(country):
    import boards_more as BM
    boards = BM.BOARDS_BY_COUNTRY.get(country, [])
    unknown = _registry_count("_unknown")
    paid, cost = [], ""
    try:
        out = subprocess.run([sys.executable, str(ROOT / "scripts/run_apify.py"), "--country", country, "--dry-run"],
                             capture_output=True, text=True, timeout=60, cwd=ROOT).stdout
        paid = re.findall(r"^\s{2}(\S+)\s+max_items=", out, re.M)
        m = re.search(r"Planned cost: (\$[\d.]+)", out)
        cost = m.group(1) if m else ""
    except (OSError, subprocess.SubprocessError):
        pass
    return {"country": country, "companies": _registry_count(country), "unknown": unknown,
            "boards": boards, "paid": paid, "paid_cost": cost, "mode": sources_mode()}


def print_sources(country):
    s = sources_info(country)
    print(f"Sources for {country} (current choice: {s['mode'].upper()})\n")
    print("FREE (always on, no cost):")
    print(f"  • {s['companies']:,} company career pages in {country} + {s['unknown']:,} 'remote / no place' companies")
    print(f"  • local job sites: {', '.join(s['boards']) or 'none for this country yet'}")
    print(f"  • {FREE_NOTE['remote']}")
    print("\nPAID (only with sources: full AND an APIFY_TOKEN in .env):")
    if s["paid"]:
        print(f"  • {', '.join(s['paid'])}  — about {s['paid_cost'] or '?'} per run, never more than the cost cap "
              f"({C.profile_value('cost_cap_usd_per_run') or '?'} USD)")
    else:
        print("  • none configured for this country")
    print("\nfree  = good coverage, $0. full = adds LinkedIn/Indeed-type sites, usually more jobs, small daily cost.")
    print("Change it in config/profile.yml → sources: free | full")


# ── schedule ────────────────────────────────────────────────────────────
def _hhmm(s):
    m = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", s.strip())
    if not m:
        raise ValueError(f"time must be HH:MM, got {s!r}")
    return int(m.group(1)), int(m.group(2))


def suggest(tz=None):
    tz = tz or home_tz()
    start = (READY_BY - RUN_HOURS) % 24
    return {"daily": f"{start:02d}:00", "sort": f"{(start - SORT_GAP_HOURS) % 24:02d}:00", "tz": tz,
            "ready_by": f"{READY_BY:02d}:00"}


def read_time(path):
    try:
        m = re.search(r"^OnCalendar=(.+)$", pathlib.Path(path).read_text(), re.M)
        return m.group(1).strip() if m else ""
    except OSError:
        return ""


def check_tz(tz):
    """Reject a time zone systemd would not understand (e.g. a typo)."""
    try:
        from zoneinfo import ZoneInfo
        ZoneInfo(tz)
    except Exception:
        raise ValueError(f"unknown time zone {tz!r}: use Area/City, e.g. Asia/Singapore, Europe/Berlin, Asia/Kolkata")
    return tz


def set_time(hhmm, tz, deploy=DEPLOY, days="*-*-*"):
    h, mi = _hhmm(hhmm)
    check_tz(tz)
    sh = (h - SORT_GAP_HOURS) % 24
    # the sort keeps running every night even with --weekdays, so Monday's run still gets a fresh sort
    sort_days = "*-*-*"
    for name, (hh, mm), days in (("kit-daily.timer", (h, mi), days), ("kit-sort.timer", (sh, mi), sort_days)):
        f = pathlib.Path(deploy) / name
        t = f.read_text()
        when = "every day" if days == "*-*-*" else "Mon–Fri"
        t = re.sub(r"\A((?:.*\n)*?\[Timer\]\n)(?:#.*\n)*",
                   lambda m: m.group(1) + f"# {hh:02d}:{mm:02d} {tz}, {when}. Set by: python3 scripts/setup.py set-time "
                   "(the nightly sort runs 5 h before the daily run).\n# Apply with: sudo bash scripts/install_timers.sh\n",
                   t, count=1)
        t, n = re.subn(r"^OnCalendar=.*$", f"OnCalendar={days} {hh:02d}:{mm:02d} {tz}", t, count=1, flags=re.M)
        if n != 1:
            raise ValueError(f"no OnCalendar= line in {f}")
        f.write_text(t)
    return read_time(pathlib.Path(deploy) / "kit-daily.timer"), read_time(pathlib.Path(deploy) / "kit-sort.timer")


# ── check ───────────────────────────────────────────────────────────────
def _systemctl(*args):
    if not shutil.which("systemctl"):
        return ""
    try:
        return subprocess.run(["systemctl", *args], capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


PRIVATE_FROM_EXAMPLE = [("config/profile.example.yml", "config/profile.yml"),
                        ("data/story-bank.example.md", "data/story-bank.md")]


def init(root=ROOT):
    """Copy the example files to the private (git-ignored) ones, never overwriting. Returns what happened."""
    out = []
    for src, dst in PRIVATE_FROM_EXAMPLE:
        s, d = pathlib.Path(root) / src, pathlib.Path(root) / dst
        if d.exists():
            out.append(f"kept your {dst}")
        elif s.exists():
            shutil.copyfile(s, d)
            out.append(f"created {dst} from {src}")
    r = pathlib.Path(root) / "data/resume.md"
    out.append("data/resume.md is there" if r.exists() else
               "next: paste your resume into data/resume.md (example: data/resume.example.md), then say 'build my profile'")
    return out


def _service_claude():
    """The `claude` the timer will use: the service PATH puts ~/.local/bin first (deploy/kit-daily.service)."""
    home = pathlib.Path.home()
    return shutil.which("claude", path=f"{home}/.local/bin:/usr/local/bin:/usr/bin:/bin")


def _claude_logged_in(claude):
    # like the daily run: load .env first (a CLAUDE_CODE_OAUTH_TOKEN / API key there counts as logged in).
    # The file is only sourced by bash, never read or printed here.
    cmd = 'set -a; [ -f ./.env ] && . ./.env; exec "$0" auth status'
    try:
        out = subprocess.run(["bash", "-c", cmd, claude], capture_output=True, text=True, timeout=60, cwd=ROOT).stdout
        return bool(re.search(r'"loggedIn":\s*true', out))
    except (OSError, subprocess.SubprocessError):
        return False


def _units_match():
    """Installed unit files == what install_timers.sh would write now. Returns list of differing units."""
    try:
        out = subprocess.run(["bash", str(ROOT / "scripts/install_timers.sh"), "--dry-run"],
                             capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    diff = []
    for name, body in re.findall(r"^### /etc/systemd/system/(\S+)\n(.*?)(?=^### |\Z)", out, re.S | re.M):
        try:
            have = (SYSTEMD / name).read_text()
        except OSError:
            diff.append(name)
            continue
        if have.strip() != body.strip():
            diff.append(name)
    return diff


def _last_run():
    """(state, text): state ok | fail | none."""
    result = _systemctl("show", "kit-daily.service", "-p", "Result", "--value")
    if result and result not in ("success", ""):
        return "fail", f"last timer run ended with '{result}' (see: journalctl -u kit-daily -n 50)"
    last = ROOT / "data/last-run.jsonl"
    rows = []
    if last.exists():
        for x in last.read_text().splitlines():
            try:
                rows.append(json.loads(x))
            except ValueError:
                pass
    if not rows:
        return "none", "no finished run yet"
    bad = [r.get("step", "?") for r in rows if r.get("rc")]
    when = rows[-1].get("at", "?")
    if bad:
        return "fail", f"last run {when}: failed steps: {', '.join(bad)}"
    return "ok", f"last run {when}: all steps ok"


def checks():
    """List of (status, text): ok | fail (blocks the daily run) | warn (nice to fix)."""
    out = []
    resume = ROOT / "data/resume.md"
    ok = resume.exists() and len(resume.read_text(errors="ignore").strip()) > 200
    out.append(("ok" if ok else "fail", "resume in data/resume.md" if ok else
                "no resume: paste yours into data/resume.md (see data/resume.example.md)"))
    if not (ROOT / "config/profile.yml").exists():
        out.append(("fail", "no config/profile.yml: python3 scripts/setup.py init, then say 'build my profile'"))
    else:
        name, country = C.profile_value("candidate.name"), (C.profile_value("default_country") or "").lower()
        ok = bool(name) and (ROOT / "countries" / f"{country}.md").exists()
        out.append(("ok" if ok else "fail", f"profile: {name} · searching {country}" if ok else
                    "profile not filled: say 'build my profile' (config/profile.yml)"))
    ok = (ROOT / "data/cv.json").exists()
    out.append(("ok" if ok else "warn", "master CV data/cv.json" if ok else "no data/cv.json yet (needed only for CV PDFs)"))
    mode = sources_mode()
    if mode == "invalid":
        out.append(("warn", "config/profile.yml → sources: must be free or full (a typo runs FREE only)"))
    else:
        out.append(("ok", f"sources: {mode}" + (" (paid ones need APIFY_TOKEN in .env)" if mode == "full" else "")))
    ok = (ROOT / ".env").exists()
    out.append(("ok" if ok else "warn", ".env exists (tip: set NOTIFY_URL there to get a phone alert when a run fails)"
                if ok else "no .env: cp deploy/env.example .env && chmod 600 .env"))
    import ai_runner as AR
    avail = AR.ready_agents(env=os.environ, kit_dir=str(ROOT))
    if avail:
        out.append(("ok", "AI agents ready (auto-failover): " + ", ".join(a for a, _ in avail)))
    else:
        out.append(("fail", "No AI agent ready (checked: " + ", ".join(AR.agent_order(os.environ)) + ")"))
    want, have = read_time(DEPLOY / "kit-daily.timer"), read_time(SYSTEMD / "kit-daily.timer")
    enabled = _systemctl("is-enabled", "kit-daily.timer") == "enabled"
    if not have or not enabled:
        out.append(("fail", "daily timer NOT installed: sudo bash scripts/install_timers.sh"))
    else:
        diff = _units_match()
        if diff:
            out.append(("fail", f"installed timer files are OLD ({', '.join(diff)}): sudo bash scripts/install_timers.sh"))
        else:
            out.append(("ok", f"daily timer installed and up to date: {have}"))
    sort_on = _systemctl("is-enabled", "kit-sort.timer") == "enabled"
    out.append(("ok" if sort_on else "warn", "nightly company sort installed" if sort_on else "nightly sort timer not installed"))
    nxt = _systemctl("show", "kit-daily.timer", "-p", "NextElapseUSecRealtime", "--value")
    if nxt:
        out.append(("ok", f"next run: {nxt}"))
    return out


def print_check():
    rows = checks()
    icon = {"ok": "✅ ", "fail": "❌ ", "warn": "⚠️  "}
    for status, text in rows:
        print(icon[status] + text)
    state, text = _last_run()
    print(icon["fail" if state == "fail" else "ok"] + text)
    ready = all(s != "fail" for s, _ in rows)
    if not ready:
        print("\nRuns by itself every day: NO — fix the ❌ lines above.")
        return 1
    if state == "fail":
        print("\nRuns by itself every day: SET UP, but the LAST RUN FAILED — read the line above, fix it, then check again.")
        return 1
    print("\nRuns by itself every day: YES — you don't need to chat again. New jobs appear each morning.")
    return 0


def state(root=ROOT):
    """('new'|'partial'|'ready', [what is missing]) from the files only. Never reads .env or the resume text."""
    root = pathlib.Path(root)
    resume = root / "data" / "resume.md"
    have_resume = resume.is_file() and resume.stat().st_size > 200
    have_profile = (root / "config" / "profile.yml").is_file()
    missing = []
    if not have_resume:
        missing.append("your resume (data/resume.md)")
    if not have_profile:
        missing.append("your settings (config/profile.yml)")
    if not (root / "data" / "cv.json").is_file():
        missing.append("your master CV (data/cv.json)")
    if not (root / ".env").is_file():
        missing.append("your .env file (job countries, optional Apify token)")
    if not have_resume and not have_profile:
        return "new", missing
    return ("partial" if missing else "ready"), missing


def print_state():
    st, missing = state()
    if st == "ready":
        print("READY: this kit is set up. Use docs/GETTING-STARTED.md section 6 for daily use; "
              "python3 scripts/setup.py check shows the schedule.")
        return 0
    head = "NEW USER" if st == "new" else "SET UP NOT FINISHED"
    print(f"{head}: still missing: " + "; ".join(missing))
    print("DO THIS NOW, without waiting to be asked: follow docs/GETTING-STARTED.md section 7 (\"set me up\"). "
          "Ask one question at a time, in plain words. Free sources by default. Never open .env.")
    return 3


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("sources"); p.add_argument("--country")
    p = sub.add_parser("suggest-time"); p.add_argument("--tz")
    p = sub.add_parser("set-time"); p.add_argument("time"); p.add_argument("--tz", required=True)
    p.add_argument("--weekdays", action="store_true", help="Mon–Fri only (default: every day)")
    sub.add_parser("show-time")
    sub.add_parser("check")
    sub.add_parser("init")
    sub.add_parser("state")
    a = ap.parse_args(argv)
    if a.cmd == "state":
        return print_state()
    if a.cmd == "init":
        for done in init():
            print(done)
        return 0
    if a.cmd == "sources":
        for c in ([a.country.lower()] if a.country else countries()):
            print_sources(c)
    elif a.cmd == "suggest-time":
        s = suggest(a.tz)
        if not a.tz:
            print(f"(time zone {s['tz']} = where you live, from work_authorization in your profile; change with --tz Area/City)")
        print(f"Suggested: daily run {s['daily']} {s['tz']} (report ready by about {s['ready_by']}), "
              f"company sort {s['sort']} {s['tz']}.\nSet it: python3 scripts/setup.py set-time {s['daily']} --tz {s['tz']}")
    elif a.cmd == "set-time":
        try:
            d, s = set_time(a.time, a.tz, days="Mon..Fri" if a.weekdays else "*-*-*")
        except ValueError as e:
            print(e, file=sys.stderr)
            return 2
        print(f"deploy/kit-daily.timer → {d}\ndeploy/kit-sort.timer  → {s}\n"
              "Now apply it on this server (needs your password):  sudo bash scripts/install_timers.sh")
    elif a.cmd == "show-time":
        print(f"in deploy/:  daily {read_time(DEPLOY / 'kit-daily.timer')} · sort {read_time(DEPLOY / 'kit-sort.timer')}")
        print(f"installed:   daily {read_time(SYSTEMD / 'kit-daily.timer') or '(not installed)'} · "
              f"sort {read_time(SYSTEMD / 'kit-sort.timer') or '(not installed)'}")
    elif a.cmd == "check":
        return print_check()
    return 0


if __name__ == "__main__":
    sys.exit(main())
