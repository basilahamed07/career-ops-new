#!/usr/bin/env python3
"""
sort_registry.py — sort the big company list (data/registry/companies.jsonl) by the countries each
company hires in, so each country's daily run reads only its own companies (+ the "unknown" ones).

How it works:
- Reads each readable company's open jobs with the kit's own readers (scan_careers.READERS), in parallel,
  politely (scripts/pool.py: per-host limits, slow down on 429/503).
- Works out each job's country with a wide place list (scripts/places.py, data/registry/places.json).
- A company goes on the list of every country one of its jobs names:
    countries/<country>.md exists  → by-country/<country>.txt   (read daily for that country)
    a country the kit doesn't cover → by-country/_other.txt     (not read daily; ready if the country is added)
    jobs, but none names a country  → by-country/_unknown.txt   (read daily, filtered by location as today)
    no open jobs                    → by-country/_dormant.txt   (not read daily; re-checked at the next sort)
- A company that fails to load keeps its previous lists (one error never removes it).

Rolling sort: each night re-sorts one-seventh of the companies, oldest first (never-sorted first), so every
company is re-sorted about once a week. Time budget REGISTRY_SORT_MINUTES (default 60): when it's up, no new
company starts, progress is saved, and the next night carries on. Own lock: data/.sort.lock.

    python3 scripts/sort_registry.py                 # tonight's seventh (what the timer runs)
    python3 scripts/sort_registry.py --all           # everything, no time limit (first full sort by hand)
    python3 scripts/sort_registry.py --failed        # re-try only the ones that failed last time
    python3 scripts/sort_registry.py --limit 50      # a small test batch
    python3 scripts/sort_registry.py --rebuild-lists # rewrite by-country/*.txt from saved results, no reading
    python3 scripts/sort_registry.py --status        # print the last run's numbers

Files: data/registry/sort-state.json (per-company results), data/registry/sort-status.json (last run),
       data/registry/by-country/*.txt  (careers_url<TAB>name per line; _other.txt adds <TAB>country codes)
"""
import argparse
import contextlib
import datetime as dt
import json
import math
import os
import signal
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402
import places as P  # noqa: E402
import pool as PL  # noqa: E402
from import_registry import load_companies  # noqa: E402

REG_DIR = C.path("data", "registry")
LOCK_FILE = C.path("data", ".sort.lock")
FRACTION = 7          # one-seventh per night
# the sort mostly waits on websites, so it runs many reads at once; per-site limits in pool.py still apply
def SORT_WORKERS():
    return int(os.environ.get("REGISTRY_SORT_WORKERS") or 64)


SAVE_EVERY = 250      # save progress after this many companies
UNKNOWN_WARN = 5000   # _unknown above this → say so in the status
SPECIAL = ("_unknown", "_other", "_dormant")

# tests replace these; None = look up scan_careers.detect / scan_careers.READERS at call time
DETECT = None
READERS = None


STOP = threading.Event()  # set on SIGTERM / Ctrl-C so queued companies are skipped at once


class _Skipped(Exception):
    """A company that was queued but not started (time budget or stop): not counted as tried."""


def _scan():
    import scan_careers as S
    return S


def detect(url):
    return (DETECT or _scan().detect)(url)


def readers():
    return READERS if READERS is not None else _scan().READERS


def now_iso():
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


# ── saved state ──────────────────────────────────────────────────────────
def _paths(reg_dir):
    return {"state": os.path.join(reg_dir, "sort-state.json"),
            "status": os.path.join(reg_dir, "sort-status.json"),
            "lists": os.path.join(reg_dir, "by-country")}


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
        f.write("\n")
    os.replace(tmp, path)


# ── which companies tonight ──────────────────────────────────────────────
def readable(companies):
    out, skipped = [], {}
    for c in companies:
        ats, _ = detect(c["careers_url"])
        if ats and ats in readers():
            out.append(c)
        else:
            skipped[c.get("ats") or "?"] = skipped.get(c.get("ats") or "?", 0) + 1
    return out, skipped


def pick(companies, state, all_=False, fraction=FRACTION, limit=None):
    """Oldest-tried first (never tried first). One-seventh of them unless all_."""
    order = sorted(companies, key=lambda c: ((state.get(c["careers_url"]) or {}).get("tried_at") or "",
                                             c["careers_url"]))
    n = len(order) if all_ else math.ceil(len(order) / max(1, fraction))
    if limit:
        n = min(n, limit)
    return order[:n]


# ── reading one company ──────────────────────────────────────────────────
def company_countries(company, matcher, stop=None, deadline=None):
    """Read one company's open jobs. Returns {"jobs": n, "countries": [iso…], "no_country": n}."""
    if (stop is not None and stop.is_set()) or (deadline is not None and time.monotonic() >= deadline):
        raise _Skipped()
    ats, info = detect(company["careers_url"])
    reader = readers().get(ats)
    if reader is None:
        raise _Skipped()
    isos, n, blank = set(), 0, 0
    for j in reader(info, company["name"], None):
        n += 1
        found = matcher.countries(j.get("location") or "")
        if found:
            isos |= found
        else:
            blank += 1
    return {"jobs": n, "countries": sorted(isos), "no_country": blank}


def record(state, company, result, error, when):
    """Update one company's saved result. A failure keeps the previous result (and so its lists)."""
    s = state.setdefault(company["careers_url"], {})
    s["tried_at"] = when
    if error is not None:
        s["failed"] = True
        s["error"] = f"{type(error).__name__}: {error}"[:200]
        s["fails"] = int(s.get("fails", 0)) + 1
        return "failed"
    s.pop("error", None)
    s["failed"] = False
    s["fails"] = 0
    s["sorted_at"] = when
    s["jobs"] = result["jobs"]
    s["countries"] = result["countries"]
    if result["jobs"] == 0:
        s["result"] = "dormant"
    elif result["countries"]:
        s["result"] = "countries"
    else:
        s["result"] = "unknown"
    return s["result"]


def _install_fetch(pool):
    """Send every reader module's HTTP through the pool (per-host limit + back-off). Returns an undo."""
    def fetch(url, data=None, headers=None, timeout=20):
        return pool.fetch(url, data=data, headers=headers, timeout=min(timeout or 20, 20))
    def gate(url):
        return pool.gate(PL.host_key(url))
    mods = {sys.modules.get(getattr(f, "__module__", "")) for f in readers().values()}
    mods |= {sys.modules.get(n) for n in ("scan_careers", "ats_extra", "ats_more", "ats_more2")}
    undo = []
    for m in mods:
        if m is not None and hasattr(m, "FETCH"):
            undo.append((m, "FETCH", m.FETCH))
            m.FETCH = fetch
        if m is not None and hasattr(m, "GATE"):  # session-based readers (ats_more): same per-host limit
            undo.append((m, "GATE", m.GATE))
            m.GATE = gate
    return lambda: [setattr(m, k, f) for m, k, f in undo]


# ── writing the lists ────────────────────────────────────────────────────
def _clean_name(s):
    return " ".join(str(s or "").replace("\t", " ").split())


def build_lists(companies, state, matcher, kit_countries):
    lists = {k: [] for k in list(kit_countries) + list(SPECIAL)}
    for c in companies:
        s = state.get(c["careers_url"]) or {}
        res = s.get("result")
        if not res:
            continue  # never sorted successfully yet
        line = f"{c['careers_url']}\t{_clean_name(c['name'])}"
        if res == "dormant":
            lists["_dormant"].append(line)
        elif res == "unknown":
            lists["_unknown"].append(line)
        else:
            other = []
            for iso in s.get("countries") or []:
                stem = matcher.kit_country(iso)
                if stem and stem in lists:
                    lists[stem].append(line)
                else:
                    other.append(iso)
            if other:
                lists["_other"].append(f"{line}\t{','.join(sorted(set(other)))}")
    return lists


def write_lists(lists, reg_dir, when):
    d = _paths(reg_dir)["lists"]
    os.makedirs(d, exist_ok=True)
    notes = {"_unknown": "jobs found, but no job names a country — read daily, filtered by location",
             "_other": "hiring in countries the kit doesn't cover yet — not read daily (3rd column: country codes)",
             "_dormant": "no open jobs at the last sort — not read daily"}
    for name, lines in lists.items():
        head = notes.get(name, f"companies with jobs in {name}")
        cols = "careers_url<TAB>name<TAB>country codes" if name == "_other" else "careers_url<TAB>name"
        tmp = os.path.join(d, f"{name}.txt.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(f"# {head}\n# written by scripts/sort_registry.py {when} · {len(lines)} companies · {cols}\n")
            for line in sorted(set(lines), key=str.lower):
                f.write(line + "\n")
        os.replace(tmp, os.path.join(d, f"{name}.txt"))


def kit_countries(matcher, countries_dir=None):
    stems = P._kit_files(countries_dir)
    return [s for s in stems if s in matcher.kit]


# ── the run ──────────────────────────────────────────────────────────────
def run(reg_dir=REG_DIR, all_=False, budget_s=None, workers=None, limit=None, fraction=FRACTION,
        matcher=None, pool=None, out=print, countries_dir=None, failed_only=False):
    paths = _paths(reg_dir)
    matcher = matcher or P.load(countries_dir=countries_dir)
    companies = load_companies(os.path.join(reg_dir, "companies.jsonl"))
    state = load_json(paths["state"], {})
    ok_rows, skipped = readable(companies)
    if failed_only:  # only the companies whose last try failed (e.g. after a reader fix)
        ok_rows = [c for c in ok_rows if (state.get(c["careers_url"]) or {}).get("failed")]
        all_ = True
    batch = pick(ok_rows, state, all_=all_, fraction=fraction, limit=limit)
    out(f"{len(companies)} companies · {len(ok_rows)} readable · tonight: {len(batch)}"
        + (f" · time budget {budget_s / 60:.0f} min" if budget_s else " · no time limit"))
    budget_s = budget_s or None  # 0 = no limit (as in scan_careers); never a zero budget that reads nothing
    started = time.monotonic()
    deadline = started + budget_s if budget_s else None
    pool = pool or PL.Pool(workers=workers, budget_s=budget_s)
    stop = STOP
    stop.clear()
    counts = {"ok": 0, "unknown": 0, "dormant": 0, "failed": 0, "not_started": 0}
    per_ats = {}
    by_url = {c["careers_url"]: c for c in batch}
    undo = _install_fetch(pool)
    done_since_save = 0
    when_start = now_iso()
    try:
        for url, res, err in pool.run(batch, lambda c: company_countries(c, matcher, stop, deadline),
                                      key=lambda c: c["careers_url"]):
            if isinstance(err, _Skipped):
                counts["not_started"] += 1
                continue
            c = by_url[url]
            kind = record(state, c, res, err, now_iso())
            a = per_ats.setdefault(c.get("ats") or "?", {"ok": 0, "failed": 0, "dormant": 0})
            if kind == "failed":
                counts["failed"] += 1
                a["failed"] += 1
            elif kind == "dormant":
                counts["dormant"] += 1
                a["dormant"] += 1
            else:
                counts["ok" if kind == "countries" else "unknown"] += 1
                a["ok"] += 1
            done_since_save += 1
            if done_since_save >= SAVE_EVERY:
                save_json(paths["state"], state)
                done_since_save = 0
    finally:
        stop.set()
        undo()
        save_json(paths["state"], state)
    counts["not_started"] += pool.stats.get("not_started", 0)
    budget_hit = bool(pool.stats.get("budget_hit")) or (counts["not_started"] > 0 and budget_s is not None)
    when = now_iso()
    lists = build_lists(companies, state, matcher, kit_countries(matcher, countries_dir))
    write_lists(lists, reg_dir, when)
    status = make_status(companies, ok_rows, skipped, state, lists, counts, per_ats, batch, budget_s,
                         budget_hit, time.monotonic() - started, when_start, all_)
    save_json(paths["status"], status)
    for line in status_lines(status):
        out(line)
    return status


def make_status(companies, ok_rows, skipped, state, lists, counts, per_ats, batch, budget_s, budget_hit,
                secs, started_at, all_):
    ok_urls = {c["careers_url"] for c in ok_rows}
    never = sum(1 for u in ok_urls if not (state.get(u) or {}).get("sorted_at"))
    return {
        "ran_at": started_at, "finished_at": now_iso(), "mode": "all" if all_ else f"1/{FRACTION}",
        "seconds": round(secs, 1), "budget_minutes": round(budget_s / 60, 1) if budget_s else None,
        "budget_hit": budget_hit, "picked": len(batch),
        "read_ok": counts["ok"] + counts["unknown"], "dormant": counts["dormant"], "failed": counts["failed"],
        "not_started": counts["not_started"], "per_system": per_ats,
        "companies": len(companies), "readable": len(ok_rows), "skipped_not_readable": skipped,
        "never_sorted": never,
        "lists": {k: len(v) for k, v in lists.items()},
        "unknown_warning": len(lists.get("_unknown", [])) > UNKNOWN_WARN,
    }


def status_lines(st):
    yield (f"sorted {st['read_ok']} · dormant {st['dormant']} · failed {st['failed']} · "
           f"not started {st['not_started']} · {st['seconds']:.0f}s")
    if st.get("budget_hit"):
        yield f"time budget reached: {st['not_started']} companies not read tonight (they go first next time)"
    skipped = st.get("skipped_not_readable") or {}
    if skipped:
        yield ("skipped (system not supported yet): " +
               ", ".join(f"{k} {v}" for k, v in sorted(skipped.items(), key=lambda x: -x[1])))
    yield f"never sorted yet: {st['never_sorted']} of {st['readable']} readable"
    lists = st.get("lists") or {}
    yield "lists: " + ", ".join(f"{k} {v}" for k, v in lists.items() if v)
    if st.get("unknown_warning"):
        yield f"note: _unknown has {lists.get('_unknown')} companies (over {UNKNOWN_WARN}) — consider reading it less often"


@contextlib.contextmanager
def sort_lock(path=LOCK_FILE):
    import fcntl
    os.makedirs(os.path.dirname(path), exist_ok=True)
    f = open(path, "w")
    try:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield False
            return
        f.write(str(os.getpid()))
        f.flush()
        yield True
    finally:
        f.close()


def _on_term(*_):
    STOP.set()  # queued companies skip at once instead of being read while the pool shuts down
    raise KeyboardInterrupt()


def rebuild_lists(reg_dir=REG_DIR, matcher=None, countries_dir=None):
    """Rewrite by-country/*.txt from the saved results (no reading). E.g. after adding a country."""
    m = matcher or P.load(countries_dir=countries_dir)
    companies = load_companies(os.path.join(reg_dir, "companies.jsonl"))
    lists = build_lists(companies, load_json(_paths(reg_dir)["state"], {}), m, kit_countries(m, countries_dir))
    write_lists(lists, reg_dir, now_iso())
    return lists


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--failed", action="store_true", help="re-try only the companies whose last try failed")
    ap.add_argument("--all", action="store_true", help="sort every readable company (no time limit unless --minutes)")
    ap.add_argument("--minutes", type=float, help="time budget (default env REGISTRY_SORT_MINUTES or 60)")
    ap.add_argument("--workers", type=int, help="threads (default env REGISTRY_SORT_WORKERS or 64)")
    ap.add_argument("--limit", type=int, help="at most N companies (testing)")
    ap.add_argument("--rebuild-lists", action="store_true", help="rewrite by-country/*.txt from saved results")
    ap.add_argument("--status", action="store_true", help="print the last run's numbers")
    a = ap.parse_args()

    if a.status:
        st = load_json(_paths(REG_DIR)["status"], None)
        if not st:
            print("No sort has run yet.")
            return
        print(f"last sort: {st.get('ran_at')} ({st.get('mode')})")
        for line in status_lines(st):
            print(line)
        return
    if not os.path.exists(os.path.join(REG_DIR, "companies.jsonl")):
        sys.exit("data/registry/companies.jsonl not found — run scripts/import_registry.py first.")
    with sort_lock() as got:
        if not got:
            print("Another sort is running (data/.sort.lock) — stopping.")
            return
        if a.rebuild_lists:
            lists = rebuild_lists(REG_DIR)
            print("lists: " + ", ".join(f"{k} {len(v)}" for k, v in lists.items() if v))
            return
        if a.minutes is not None:
            budget = a.minutes * 60
        elif a.all or a.failed:
            budget = None
        else:
            budget = float(os.environ.get("REGISTRY_SORT_MINUTES") or 60) * 60
        # a stop from systemd / Ctrl-C: stop starting new companies, save what we have
        signal.signal(signal.SIGTERM, _on_term)
        signal.signal(signal.SIGINT, _on_term)
        try:
            run(all_=a.all, budget_s=budget, workers=a.workers or SORT_WORKERS(), limit=a.limit,
                failed_only=a.failed)
        except KeyboardInterrupt:
            rebuild_lists(REG_DIR)
            print("stopped — progress saved and lists updated; the next run carries on.")


if __name__ == "__main__":
    main()
