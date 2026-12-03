#!/usr/bin/env python3
"""
tracker.py — your application pipeline in data/tracker.md (a Markdown table you can also edit by hand).

    python scripts/tracker.py add --url URL --company "Acme" --title "AI Engineer" --country uae --score 4.2
    python scripts/tracker.py set URL_or_company --status applied [--note "via LinkedIn"]
    python scripts/tracker.py list [--status applied]
    python scripts/tracker.py due            # follow-ups and next actions due today
    python scripts/tracker.py stats          # funnel: shown → applied → interview → offer
    python scripts/tracker.py import-run data/runs/2026-11-17-uae.json   # bulk add (status new, no duplicates)
    python scripts/tracker.py set URL --follow-up 2026-12-01 --visa POSITIVE --legit OK
    python scripts/tracker.py history URL    # every status change with its date
    python scripts/tracker.py dedupe         # find the same job saved twice (same link or same company+title)
    python scripts/tracker.py dashboard      # data/dashboard.html — funnel, due actions, filterable table
    python scripts/tracker.py ics            # data/followups.ics — import into Google/Apple/Outlook calendar

Statuses (in order): new · shortlisted · evaluated · ready · applied · followed-up · interview · offer
                     · rejected · skipped · closed
"""
import argparse
import contextlib
import datetime as dt
import json
import os
import html
import re
import sys
import threading
import time
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

FILE = C.path("data", "tracker.md")
COLS = ["date", "country", "score", "company", "title", "url", "status", "updated", "notes",
        "visa", "legit", "follow_up"]
HIST = C.path("data", "tracker-history.jsonl")
STATUSES = ["new", "shortlisted", "evaluated", "ready", "applied", "followed-up", "interview", "offer",
            "rejected", "skipped", "closed"]
ALIASES = {"ready to apply": "ready", "follow-up": "followed-up", "followup": "followed-up", "interviewing": "interview"}
HEADER = """# Tracker — every job shown, evaluated or applied to

Statuses: new · shortlisted · evaluated · ready · applied · followed-up · interview · offer · rejected · skipped · closed
Edit by hand or with `python scripts/tracker.py`.

"""


_RLOCKS = {}
_HELD = {}   # lock path -> [depth, fd]; only touched while holding that path's RLock
_GUARD = threading.Lock()


@contextlib.contextmanager
def locked(file=None, timeout=30):
    """Exclusive inter-process lock (fcntl.flock on <tracker>.lock) around a read-modify-write.

    Any script that changes the tracker must do:
        with tracker.locked():
            rows = tracker.load()      # re-read INSIDE the lock, right before changing
            ...modify rows...
            tracker.save(rows)
    so it never overwrites another process's save. Re-entrant in the same thread. Waits up to `timeout`
    seconds, then raises TimeoutError (an OSError). Where flock is missing it falls back to the thread lock."""
    lock_path = (file or FILE) + ".lock"
    with _GUARD:
        rl = _RLOCKS.setdefault(lock_path, threading.RLock())
    with rl:
        held = _HELD.get(lock_path)
        if held:
            held[0] += 1
        else:
            fd = None
            try:
                import fcntl
                os.makedirs(os.path.dirname(lock_path), exist_ok=True)
                fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
                end = time.monotonic() + timeout
                while True:
                    try:
                        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        break
                    except BlockingIOError:
                        if time.monotonic() >= end:
                            raise TimeoutError("The tracker is busy; try again in a moment.")
                        time.sleep(0.05)
            except ImportError:
                fd = None
            except BaseException:
                if fd is not None:
                    os.close(fd)
                raise
            held = _HELD[lock_path] = [1, fd]
        try:
            yield
        finally:
            held[0] -= 1
            if held[0] == 0:
                del _HELD[lock_path]
                if held[1] is not None:
                    os.close(held[1])   # closing releases the flock


def load(file=None):
    file = file or FILE
    rows = []
    if not os.path.exists(file):
        return rows
    header = None
    with open(file, encoding="utf-8") as fh:
        text = fh.read()
    for line in text.splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if header is None:
            header = [c.lower() for c in cells]
            continue
        if set("".join(cells)) <= set("-: "):
            continue
        row = {k: "" for k in COLS}
        for k, v in zip(header, cells):
            if k in row:
                row[k] = v
        if row["status"].startswith("status="):
            row["status"] = row["status"][7:]
        row["status"] = ALIASES.get(row["status"].lower(), row["status"].lower())
        rows.append(row)
    return rows


def save(rows, file=None):
    file = file or FILE
    os.makedirs(os.path.dirname(file), exist_ok=True)
    tmp = f"{file}.{os.getpid()}.{threading.get_ident()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(HEADER)
        f.write("| " + " | ".join(COLS) + " |\n")
        f.write("|" + "|".join("---" for _ in COLS) + "|\n")
        for r in rows:
            f.write("| " + " | ".join(str(r.get(k, "")).replace("|", "/") for k in COLS) + " |\n")
    os.replace(tmp, file)


def norm_url(u):
    """Same job, different tracking junk: drop utm/ref params, fragment, trailing slash, www."""
    try:
        p = urllib.parse.urlsplit((u or "").strip())
    except ValueError:
        return (u or "").strip().lower()
    keep = [(k, v) for k, v in urllib.parse.parse_qsl(p.query)
            if not re.match(r"(utm_|ref|source|gh_src|lever-source|trk|trackingid)", k, re.I)]
    host = p.netloc.lower().removeprefix("www.")
    return urllib.parse.urlunsplit((p.scheme.lower(), host, p.path.rstrip("/"), urllib.parse.urlencode(keep), ""))


def job_key(r):
    return re.sub(r"[^a-z0-9]+", " ", f"{r['company']} {r['title']}".lower()).strip()


def log(url, event, detail="", hist=None):
    hist = hist or HIST
    os.makedirs(os.path.dirname(hist), exist_ok=True)
    with open(hist, "a", encoding="utf-8") as f:
        f.write(json.dumps({"date": today(), "url": url, "event": event, "detail": detail}, ensure_ascii=False) + "\n")


def duplicates(rows, new=None):
    """Rows that are the same job: same normalised URL, or same company+title."""
    by_url, by_key, out = {}, {}, []
    for r in ([*rows, new] if new else rows):
        u, k = norm_url(r["url"]), job_key(r)
        if u in by_url or (k and k in by_key):
            out.append((r, by_url.get(u) or by_key.get(k)))
        by_url.setdefault(u, r)
        if k:
            by_key.setdefault(k, r)
    return out


def default_follow_up(r):
    """Explicit follow_up date, else a sensible default for the status."""
    if r.get("follow_up"):
        return r["follow_up"][:10]
    gap = {"applied": 7, "followed-up": 7, "interview": 5, "ready": 2, "new": 10, "shortlisted": 10}.get(r["status"])
    if gap is None:
        return ""
    try:
        return (dt.date.fromisoformat((r["updated"] or r["date"])[:10]) + dt.timedelta(days=gap)).isoformat()
    except ValueError:
        return ""


def find(rows, key):
    key_l = key.lower()
    hits = [r for r in rows if r["url"] == key] or [r for r in rows if norm_url(r["url"]) == norm_url(key)] \
        or [r for r in rows if r["company"].lower() == key_l]
    if len(hits) > 1:
        sys.exit(f"'{key}' matches {len(hits)} rows — use the URL.")
    if not hits:
        sys.exit(f"No row for '{key}'.")
    return hits[0]


def today():
    return dt.date.today().isoformat()


def days_since(s):
    try:
        return (dt.date.today() - dt.date.fromisoformat(s[:10])).days
    except ValueError:
        return 0


def due_items(rows):
    out = []
    for r in rows:
        s, d = r["status"], days_since(r["updated"] or r["date"])
        if s == "applied" and d >= 7:
            out.append((r, f"follow up — applied {d} days ago (modes/followup.md)"))
        elif s == "followed-up" and d >= 7:
            out.append((r, f"second follow-up or move on — {d} days since the last one"))
        elif s == "interview" and d >= 5:
            out.append((r, f"ask for an update — {d} days since the interview"))
        elif s == "ready" and d >= 2:
            out.append((r, f"CV is ready since {d} days — apply before the post closes"))
        elif s in ("new", "shortlisted") and d >= 10:
            out.append((r, f"still '{s}' after {d} days — decide: apply or skip (check it's open: scripts/check_liveness.py --tracker)"))
    return out


APPLIED_OR_LATER = ("applied", "followed-up", "interview", "offer", "rejected", "closed")
HIDE_FROM_TO_APPLY = APPLIED_OR_LATER + ("skipped",)


def _clean(v, n=200):
    return re.sub(r"\s+", " ", str(v or "")).strip()[:n]


def track(url, status, job=None, root=None):
    """Set one job's status (add it first if missing). root = a kit folder: only its data/ files are written.
    Used by the website buttons. Returns a copy of the row plus "previous" (status before the click, or "new"
    for a fresh row) and "created" (True when this click added the row for `url`). Keeps the history log.
    If the same company+title is tracked under another link, the clicked link gets its own row too, so every
    link ever shown is in the tracker (prescore / site hiding read urls); the other row gets the status as well."""
    status = check_status(status)
    job = job or {}
    file = os.path.join(root, "data", "tracker.md") if root else None
    hist = os.path.join(root, "data", "tracker-history.jsonl") if root else None
    with locked(file):
        rows = load(file)
        r = next((x for x in rows if norm_url(x["url"]) == norm_url(url)), None)
        created, previous = False, None
        if r is None:
            new = {c: "" for c in COLS}
            new.update(date=today(), country=_clean(job.get("country"), 40), score=_clean(job.get("score"), 10),
                       company=_clean(job.get("company"), 120) or "Unknown", title=_clean(job.get("title")),
                       url=_clean(url, 2000), status="new", updated=today())
            others = [x for x in rows if job_key(x) and job_key(x) == job_key(new)]
            previous = others[0]["status"] if others else "new"
            for o in others:   # same job under another link: keep them in step
                if o["status"] != status:
                    log(o["url"], "status", f"{o['status']} → {status}", hist)
                o["status"], o["updated"] = status, today()
            rows.append(new)
            r, created = new, True
            log(new["url"], "added", "new", hist)
        else:
            previous = r["status"]
        old = r["status"]
        r["status"] = status
        r["updated"] = today()
        if old != status:
            log(r["url"], "status", f"{old} → {status}", hist)
        save(rows, file)
        out = dict(r)
        out["previous"], out["created"] = previous, created
        return out


def untrack(url, restore=None, root=None):
    """Undo for a click that created a row: remove the row for `url` (and put other rows of the same job
    back to `restore`). Leaves rows that have notes. Returns True if a row was removed."""
    file = os.path.join(root, "data", "tracker.md") if root else None
    hist = os.path.join(root, "data", "tracker-history.jsonl") if root else None
    with locked(file):
        rows = load(file)
        r = next((x for x in rows if norm_url(x["url"]) == norm_url(url)), None)
        if r is None or r["notes"]:
            return False
        rows.remove(r)
        if restore:
            restore = check_status(restore)
            for o in rows:
                if job_key(o) and job_key(o) == job_key(r) and o["status"] != restore:
                    log(o["url"], "status", f"{o['status']} → {restore}", hist)
                    o["status"], o["updated"] = restore, today()
        log(r["url"], "removed", "undo", hist)
        save(rows, file)
        return True


def applied_since(days=7, hist=None):
    """Number of different jobs moved to 'applied' in the last N days (from the history log)."""
    hist = hist or HIST
    cutoff = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    urls = set()
    try:
        with open(hist, encoding="utf-8") as f:
            for line in f:
                try:
                    ev = json.loads(line)
                except ValueError:
                    continue
                if ev.get("date", "") > cutoff and ev.get("detail", "").endswith("→ applied"):
                    urls.add(norm_url(ev.get("url", "")))
    except OSError:
        pass
    return len(urls)


STAGE_COLOR = {"new": "#94a3b8", "shortlisted": "#64748b", "evaluated": "#0ea5e9", "ready": "#6366f1",
               "applied": "#2563eb", "followed-up": "#7c3aed", "interview": "#d97706", "offer": "#16a34a",
               "rejected": "#dc2626", "skipped": "#9ca3af", "closed": "#9ca3af"}
FUNNEL = [("Shown", None), ("Shortlisted+", ("shortlisted", "evaluated", "ready", "applied", "followed-up", "interview",
                                             "offer", "rejected")),
          ("Applied", ("applied", "followed-up", "interview", "offer", "rejected")),
          ("Interview", ("interview", "offer")), ("Offer", ("offer",))]


def e(v):
    return html.escape(str(v or ""), quote=True)


def dashboard(rows):
    from collections import Counter
    st = Counter(r["status"] for r in rows)
    due = due_items(rows)
    funnel = []
    for label, group in FUNNEL:
        n = len(rows) if group is None else sum(1 for r in rows if r["status"] in group)
        funnel.append((label, n))
    top = max([n for _, n in funnel] + [1])
    bars = "".join(f'<div class="bar"><span>{e(l)}</span><i style="width:{max(2, n * 100 // top)}%"></i><b>{n}</b></div>'
                   for l, n in funnel)
    chips = "".join(f'<span class="chip" style="background:{STAGE_COLOR.get(s_, "#999")}">{e(s_)} {st[s_]}</span>'
                    for s_ in STATUSES if st[s_])
    due_html = "".join(f'<li><b>{e(r["company"])}</b> — {e(r["title"])}<br><small>{e(w)}</small> '
                       f'<a href="{e(r["url"])}" target="_blank" rel="noopener noreferrer">open</a></li>'
                       for r, w in due) or "<li>Nothing due today ✅</li>"
    countries = Counter(r["country"] or "—" for r in rows)
    cty = " · ".join(f"{e(c)} {n}" for c, n in countries.most_common())
    trs = []
    order = {s_: i for i, s_ in enumerate(reversed(STATUSES))}
    for r in sorted(rows, key=lambda r: (-order.get(r["status"], 0), r["score"] or "0"), reverse=False):
        v, lg = r.get("visa", ""), r.get("legit", "")
        trs.append(
            f'<tr data-s="{e(r["status"])}"><td><span class="chip pill s-{e(r["status"])}" style="background:{STAGE_COLOR.get(r["status"], "#999")}">'
            f'{e(r["status"])}</span></td><td>{e(r["score"])}</td><td>{e(r["company"])}</td>'
            f'<td><a href="{e(r["url"])}" target="_blank" rel="noopener noreferrer">{e(r["title"]) or "open"}</a></td>'
            f'<td>{e(r["country"])}</td><td class="v-{e(v)}">{e(v)}</td><td class="l-{e(lg)}">{e(lg)}</td>'
            f'<td>{e(default_follow_up(r))}</td><td>{e(r["updated"])}</td><td>{e(r["notes"])}</td></tr>')
    interviews = st["interview"] + st["offer"]
    applied = sum(st[x] for x in ("applied", "followed-up", "interview", "offer", "rejected"))
    rate = f"{interviews / applied:.0%}" if applied else "—"
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>Job tracker</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>body{{font:15px system-ui,sans-serif;margin:24px;color:#0f172a;background:#f8fafc}}h1{{margin:0 0 4px}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:16px}}
.card{{background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:14px 16px}}
.bar{{display:flex;align-items:center;gap:8px;margin:6px 0}}.bar span{{width:90px}}.bar i{{display:block;height:14px;background:#2563eb;border-radius:4px}}
.chip{{color:#fff;border-radius:999px;padding:2px 9px;font-size:12px;white-space:nowrap}}table{{border-collapse:collapse;width:100%;background:#fff}}
th,td{{border-bottom:1px solid #e2e8f0;padding:6px 8px;text-align:left;vertical-align:top;font-size:13px}}th{{background:#f1f5f9;position:sticky;top:0}}
.v-BLOCKED,.l-SUSPICIOUS{{color:#dc2626;font-weight:600}}.v-POSITIVE,.l-OK{{color:#16a34a;font-weight:600}}.l-CAUTION{{color:#d97706;font-weight:600}}
input,select{{padding:6px 8px;border:1px solid #cbd5e1;border-radius:6px;margin:8px 8px 8px 0}}ul{{padding-left:18px}}</style>
<h1>Job tracker</h1><div>{len(rows)} jobs · applied {applied} · interviews {interviews} · offers {st["offer"]} · interview rate {rate}<br><small>{cty}</small></div>
<p>{chips}</p>
<div class="grid"><div class="card"><h3>Funnel</h3>{bars}</div><div class="card"><h3>Do today</h3><ul>{due_html}</ul></div></div>
<h3>All jobs</h3><input id="q" placeholder="Filter: company, title, country…"><select id="s"><option value="">all stages</option>
{"".join(f'<option>{e(x)}</option>' for x in STATUSES)}</select>
<table id="t"><tr><th>Stage</th><th>Score</th><th>Company</th><th>Role</th><th>Country</th><th>Visa</th><th>Legit</th><th>Next follow-up</th><th>Updated</th><th>Notes</th></tr>
{"".join(trs)}</table>
<script>const q=document.getElementById('q'),s=document.getElementById('s'),rows=[...document.querySelectorAll('#t tr[data-s]')];
function f(){{const t=q.value.toLowerCase();rows.forEach(r=>r.style.display=(r.textContent.toLowerCase().includes(t)&&(!s.value||r.dataset.s===s.value))?'':'none')}}
q.oninput=s.onchange=f;</script></html>"""


def ics(rows):
    def esc(t):
        return str(t).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", " ")
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//job-finder//tracker//EN"]
    for r in rows:
        d = default_follow_up(r)
        if not d:
            continue
        day = d.replace("-", "")
        uid = re.sub(r"[^a-z0-9]", "", norm_url(r["url"]).lower())[:60] or job_key(r).replace(" ", "")
        out += ["BEGIN:VEVENT", f"UID:{uid}@job-finder", f"DTSTAMP:{now}", f"DTSTART;VALUE=DATE:{day}",
                f"SUMMARY:{esc('Job: ' + r['status'] + ' — ' + r['company'] + ' / ' + r['title'])}",
                f"DESCRIPTION:{esc(r['url'])}", "END:VEVENT"]
    out.append("END:VCALENDAR")
    return "\r\n".join(out) + "\r\n"


def check_status(s_):
    st = ALIASES.get(s_, s_)
    if st not in STATUSES:
        sys.exit(f"Unknown status '{s_}'. Use one of: {', '.join(STATUSES)}")
    return st


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a_add = sub.add_parser("add")
    for k in ("url", "company", "title", "country"):
        a_add.add_argument(f"--{k}", required=k in ("url", "company"))
    a_add.add_argument("--score", default="")
    a_add.add_argument("--status", default="new")
    a_add.add_argument("--note", default="")
    a_add.add_argument("--visa", default="", help="BLOCKED / UNCLEAR / POSITIVE (from job_signals.py)")
    a_add.add_argument("--legit", default="", help="OK / CAUTION / SUSPICIOUS (from job_signals.py)")
    a_add.add_argument("--follow-up", default="", help="YYYY-MM-DD")
    a_add.add_argument("--force", action="store_true", help="add even if it looks like a duplicate")
    a_set = sub.add_parser("set")
    a_set.add_argument("key", help="URL or company name")
    for k in ("status", "score", "note", "visa", "legit"):
        a_set.add_argument(f"--{k}")
    a_set.add_argument("--follow-up")
    a_list = sub.add_parser("list")
    a_list.add_argument("--status")
    sub.add_parser("due")
    sub.add_parser("stats")
    sub.add_parser("dedupe")
    sub.add_parser("dashboard")
    sub.add_parser("ics")
    a_h = sub.add_parser("history")
    a_h.add_argument("key", nargs="?")
    a_imp = sub.add_parser("import-run")
    a_imp.add_argument("file")
    a = ap.parse_args()
    if a.cmd in ("add", "set", "import-run"):
        with locked():      # re-reads the file inside the lock, right before changing and saving
            _run(a)
    else:
        _run(a)


def _run(a):
    rows = load()
    if a.cmd == "add":
        status = check_status(a.status)
        new = {"date": today(), "country": a.country or "", "score": a.score, "company": a.company,
               "title": a.title or "", "url": a.url, "status": status, "updated": today(), "notes": a.note,
               "visa": a.visa, "legit": a.legit, "follow_up": a.follow_up}
        dups = duplicates(rows, new)
        if dups and not a.force:
            sys.exit(f"Looks like a duplicate of: {dups[0][1]['company']} — {dups[0][1]['title']} "
                     f"({dups[0][1]['status']}). Use `set` to update it, or --force to add anyway.")
        rows.append(new)
        save(rows)
        log(a.url, "added", status)
        print(f"Added: {a.company} — {a.title}")
    elif a.cmd == "set":
        r = find(rows, a.key)
        if a.status:
            old, r["status"] = r["status"], check_status(a.status)
            if old != r["status"]:
                log(r["url"], "status", f"{old} → {r['status']}")
        for k in ("score", "visa", "legit"):
            if getattr(a, k):
                r[k] = getattr(a, k)
        if a.follow_up:
            r["follow_up"] = a.follow_up
            log(r["url"], "follow_up", a.follow_up)
        if a.note:
            r["notes"] = (r["notes"] + "; " if r["notes"] else "") + a.note
            log(r["url"], "note", a.note)
        r["updated"] = today()
        save(rows)
        print(f"Updated: {r['company']} → {r['status']}")
    elif a.cmd == "list":
        for r in rows:
            if not a.status or r["status"] == a.status:
                print(f"{r['status']:<12} {r['score']:<4} {r['company'][:24]:<24} {r['title'][:40]:<40} {r['url']}")
    elif a.cmd == "due":
        items = due_items(rows)
        if not items:
            print("Nothing due today ✅")
        for r, what in items:
            print(f"• {r['company']} — {r['title']}: {what}\n  {r['url']}")
    elif a.cmd == "stats":
        from collections import Counter
        c = Counter(r["status"] for r in rows)
        applied = sum(c[s_] for s_ in ("applied", "followed-up", "interview", "offer", "rejected"))
        interviews = c["interview"] + c["offer"]
        print(f"Total {len(rows)} · applied {applied} · interviews {interviews} · offers {c['offer']}")
        if applied:
            print(f"Interview rate {interviews / applied:.0%}")
        print(" · ".join(f"{s_} {c[s_]}" for s_ in STATUSES if c[s_]))
    elif a.cmd == "dedupe":
        d = duplicates(rows)
        if not d:
            print("No duplicates ✅")
        for later, first in d:
            print(f"• {later['company']} — {later['title']} ({later['status']}) duplicates "
                  f"{first['status']} row: {first['url']}")
    elif a.cmd == "dashboard":
        out = C.path("data", "dashboard.html")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "w", encoding="utf-8") as f:
            f.write(dashboard(rows))
        print(f"Wrote {out} — open it in a browser.")
    elif a.cmd == "ics":
        out = C.path("data", "followups.ics")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "w", encoding="utf-8", newline="") as f:
            f.write(ics(rows))
        print(f"Wrote {out} — import it into your calendar.")
    elif a.cmd == "history":
        if not os.path.exists(HIST):
            print("No history yet.")
            return
        key = norm_url(a.key) if a.key and a.key.startswith("http") else (a.key or "").lower()
        for line in open(HIST, encoding="utf-8"):
            ev = json.loads(line)
            row = next((r for r in rows if r["url"] == ev["url"]), None)
            name = f"{row['company']} — {row['title']}" if row else ev["url"]
            if not key or key in (norm_url(ev["url"]), (row or {}).get("company", "").lower()):
                print(f"{ev['date']}  {ev['event']:<10} {ev['detail']:<28} {name}")
    elif a.cmd == "import-run":
        with open(a.file, encoding="utf-8") as f:
            jobs = json.load(f).get("jobs", [])
        n = skipped = 0
        for j in jobs:
            if not j.get("url"):
                continue
            new = {"date": today(), "country": "", "score": j.get("score", ""), "company": j.get("company", ""),
                   "title": j.get("title", ""), "url": j["url"], "status": "new", "updated": today(), "notes": "",
                   "visa": "", "legit": "", "follow_up": ""}
            if duplicates(rows, new):
                skipped += 1
                continue
            rows.append(new)
            log(j["url"], "added", "new")
            n += 1
        save(rows)
        print(f"Imported {n} jobs ({skipped} skipped as duplicates).")


if __name__ == "__main__":
    main()
