#!/usr/bin/env python3
"""
prescore.py — FREE pre-score: cheap deterministic gates + keyword score, no AI.

Reads today's data/runs/<date>-*<country>*.json, drops what the gates G1/G3/G4/G5/G6/G8
reject, scores the rest against the resume skills, and writes the top N to
data/shortlist/<date>-<country>.json so the AI step only deep-scores those.

    python3 scripts/prescore.py --country singapore --top 30 [--date YYYY-MM-DD]
"""
import argparse
import datetime as dt
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

TITLE_ONLY_DEALBREAKERS = ["unpaid", "internship", "intern "]   # matched on title + job_type only
FIXED_DEALBREAKERS = TITLE_ONLY_DEALBREAKERS + ["pay to apply", "registration fee"]
VISA_WORDS = re.compile(r"visa|sponsor|relocat|work pass|employment pass", re.I)
MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


# ── candidate facts (from the resume, never hardcoded) ───────────────────
def my_years(resume_text):
    """Years of experience: a stated "N+ years" phrase, else the span of dated roles."""
    m = re.search(r"(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)\b[^.\n]{0,40}experience"
                  r"|(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)\b", resume_text or "", re.I)
    if m:
        return float(m.group(1) or m.group(2))
    rng = re.findall(r"([A-Za-z]{3})[a-z]*\.?\s+(\d{4})\s*[-–—]\s*(?:([A-Za-z]{3})[a-z]*\.?\s+(\d{4})|(Present|Current|Now))",
                     resume_text or "", re.I)
    if not rng:
        return 0.0
    today = dt.date.today()
    months = set()
    for a, ay, b, by, pres in rng:
        if a.lower() not in MONTHS:
            continue
        s = int(ay) * 12 + MONTHS[a.lower()]
        if pres:
            e = today.year * 12 + today.month
        elif b.lower() in MONTHS:
            e = int(by) * 12 + MONTHS[b.lower()]
        else:
            continue
        months.update(range(s, e + 1))      # union so overlapping roles count once
    return round(max(len(months) - 1, 0) / 12, 1) if months else 0.0


def resume_skills(resume_text):
    """Lower-cased skill terms from the TECHNICAL SKILLS block."""
    out, inside = set(), False
    for line in (resume_text or "").splitlines():
        s = line.strip()
        if re.match(r"^technical skills\b", s, re.I):
            inside = True
            continue
        if inside:
            if s and s.upper() == s and not re.search(r"[a-z]", s):
                break                        # next ALL-CAPS heading
            body = s.split(":", 1)[1] if ":" in s else s
            for t in re.split(r"[,:;/|]", body):
                t = t.strip().lower()
                if 2 <= len(t) <= 40:
                    out.add(t)
    return out


# ── job facts ────────────────────────────────────────────────────────────
_YEARS = re.compile(r"(?<![\d.])(\d{1,2})\s*(?:\+|(?:-|–|—|to)\s*\d{1,2}\s*\+?)?\s*(?:years?|yrs?)\b", re.I)


_NUM = r"(?<![\d.])(\d{1,2})\s*(?:\+|(?:-|–|—|to)\s*\d{1,2}\s*\+?)?\s*(?:years?|yrs?)\b"
_EXP_AFTER = re.compile(_NUM + r"[^.\n]{0,40}?\bexp", re.I)
_EXP_BEFORE = re.compile(r"\b(?:at least|minimum(?: of)?|min\.?|over)\s+" + _NUM, re.I)


def min_years(job):
    """Minimum years required. years_text is trusted; description only counts near 'experience'."""
    m = _YEARS.search(str(job.get("years_text") or ""))
    if m and int(m.group(1)) <= 25:
        return float(m.group(1))
    desc = str(job.get("description") or "")
    found = [int(x.group(1)) for rx in (_EXP_AFTER, _EXP_BEFORE) for x in rx.finditer(desc)]
    found = [n for n in found if n <= 25]
    return float(min(found)) if found else None


def norm_url(u):
    u = (u or "").strip().lower()
    u = re.sub(r"[?#].*$", "", u)
    return re.sub(r"^https?://(www\.)?", "", u).rstrip("/")


def _blacklist():
    p = C.path("data", "blacklist.md")
    if not os.path.exists(p):
        return []
    with open(p, encoding="utf-8") as f:
        return [re.split(r"\s+[—-]\s+", l[2:].strip())[0].lower()
                for l in f.read().splitlines() if l.startswith("- ")]


def _job_text(job):
    return " ".join(str(job.get(k) or "") for k in ("title", "job_type", "description"))


# A "Remote" job counts for the country only if it is open to it: the location or the text names the country,
# its region, or "worldwide". "Remote – US", "Remote (EMEA)" for Singapore → dropped as "country".
GLOBAL_WORDS = ["worldwide", "anywhere", "global", "globally", "any location", "any country", "international"]
REGION_WORDS = {
    "singapore": ["APAC", "Asia", "Asia Pacific", "Asia-Pacific", "Southeast Asia", "South East Asia", "ASEAN", "SEA region"],
    "india": ["APAC", "Asia", "Asia Pacific", "Asia-Pacific", "South Asia"],
    "japan": ["APAC", "Asia", "Asia Pacific", "Asia-Pacific"],
    "australia": ["APAC", "Asia Pacific", "Asia-Pacific", "ANZ", "Oceania"],
    "uae": ["Middle East", "MENA", "GCC", "EMEA"], "saudi": ["Middle East", "MENA", "GCC", "EMEA"],
    "usa": ["North America", "Americas", "US", "USA", "United States"],
    "canada": ["North America", "Americas"],
}
EUROPE = ["Europe", "EU", "EMEA", "European Union", "CET", "DACH"]
for _c in ("germany", "uk", "ireland", "france", "spain", "portugal", "italy", "netherlands", "luxembourg",
           "switzerland", "sweden", "poland"):
    REGION_WORDS[_c] = EUROPE
_REMOTE = re.compile(r"\b(remote|anywhere|work from home|wfh|telecommute)\b", re.I)
# words that may sit next to "Remote" without naming a place ("Fully Remote", "Remote job", "Remote-first, hybrid OK")
_FILLER = re.compile(r"\b(fully|full|first|remote|anywhere|work from home|wfh|telecommute|job|jobs|position|role|"
                     r"only|friendly|based|optional|hybrid|or|and|ok)\b", re.I)


def _names(text, words):
    # short all-caps codes ("US", "EU", "APAC") must match in capitals, so "join us" is not the USA
    return any(w and (re.search(rf"(?<![A-Za-z0-9]){re.escape(w)}(?![A-Za-z0-9])", text) if w.isupper() and len(w) <= 5
                      else C._word_re(w).search(text)) for w in words)


def remote_ok(job, ctx):
    """For a remote / blank location: True when the job looks open to our country."""
    loc = str(job.get("location") or "")
    words = ctx.get("words", [])
    region = REGION_WORDS.get((ctx.get("country") or "").lower(), [])
    if _names(loc, words + region + GLOBAL_WORDS):
        return True
    rest = re.sub(r"[^A-Za-z]+", " ", _FILLER.sub(" ", loc)).strip()
    if rest:                       # "Remote - US", "Remote, Germany": names somewhere else
        return False
    desc = str(job.get("description") or "")
    if not desc.strip():
        return True                # nothing to go on: let the AI decide
    return _names(desc, words + region + GLOBAL_WORDS)


# Titles too senior for the candidate.
# TOP_TITLES are dropped when the candidate has under 8 years. SENIOR_TITLES ("Senior", "Lead", "Manager") are NOT
# dropped — some are a good fit ("Lead Engineer/Engineer", banks' "Senior Officer") — they get a score penalty
# under 5 years, so they sink below the better fits and only reach the AI when there is room.
# not top: "Member of Technical Staff" (normal mid-level title at AI labs), "Research Fellow" (junior research post),
# "Assistant/Associate Vice President" and "AVP" (mid-level bank grades)
TOP_TITLES = re.compile(r"(?<!technical )\bstaff\b|\b(principal|distinguished|director|head of|chief|cto)\b"
                        r"|(?<!assistant )(?<!associate )\b(vp|vice president)\b", re.I)
SENIOR_TITLES = re.compile(r"\b(lead|manager)\b|\b(senior|sr)\b(?!\s+(officer|associate|executive|analyst))", re.I)
SENIOR_PENALTY = 20


def too_senior_title(title, my_years):
    return my_years is not None and my_years < 8 and bool(TOP_TITLES.search(title or ""))


def senior_penalty(title, my_years):
    return SENIOR_PENALTY if my_years is not None and my_years < 5 and SENIOR_TITLES.search(title or "") else 0


def gate(job, ctx):
    """Return the drop reason (link|seen|checked|country|role|senior|dealbreaker|years) or None to keep."""
    url = str(job.get("url") or "")
    if not re.match(r"https?://", url):
        return "link"
    if norm_url(url) in ctx.get("seen", set()):
        return "seen"
    if norm_url(url) in ctx.get("checked", set()):
        return "checked"
    loc = job.get("location") or ""
    words = ctx.get("words", [])
    if loc.strip() and not C.location_matches(loc, words):
        return "country"
    if words and ctx.get("strict_remote") and not _names(loc, words) and \
            (not loc.strip() or _REMOTE.search(loc)) and not remote_ok(job, ctx):
        return "country"
    if not C.title_matches(job.get("title"), ctx.get("roles", []), ctx.get("keywords", [])):
        return "role"
    if too_senior_title(job.get("title"), ctx.get("my_years")):
        return "senior"
    text = _job_text(job).lower() + " "
    head = f'{job.get("title") or ""} {job.get("job_type") or ""} '.lower()
    company = (job.get("company") or "").lower()
    if any(w and w in (head if w in TITLE_ONLY_DEALBREAKERS else text)
           for w in ctx.get("dealbreakers", FIXED_DEALBREAKERS)) or \
            any(b and b in company for b in ctx.get("blacklist", [])):
        return "dealbreaker"
    mine, need = ctx.get("my_years"), min_years(job)
    if mine is not None and need is not None and need > mine:
        return "years"
    return None


def score(job, skills, roles, keywords=(), my_years=None):
    text = _job_text(job)
    hits = sum(1 for s in skills if C._word_re(s).search(text))
    pts = min(60.0, 60.0 * hits / max(8, min(len(skills), 20)))
    title = job.get("title")
    if C.title_matches(title, roles, []):
        pts += 25
    elif C.title_matches(title, [], list(keywords)):
        pts += 10
    if VISA_WORDS.search(job.get("description") or ""):
        pts += 10
    if job.get("salary_text"):
        pts += 5
    pts -= senior_penalty(title, my_years)
    return round(max(0.0, min(pts, 100.0)), 1)


# ── jobs the AI already deep-checked (so a 7-day window doesn't re-check them every day) ──
CHECKED_DAYS = 30


def checked_path():
    return C.path("data", "evaluated.jsonl")


def load_checked(today=None, days=CHECKED_DAYS):
    """URLs deep-checked by the AI step in the last `days` days."""
    today = today or dt.date.today()
    cutoff = (today - dt.timedelta(days=days)).isoformat()
    out = set()
    try:
        with open(checked_path(), encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if r.get("date", "") >= cutoff and r.get("url"):
                    out.add(norm_url(r["url"]))
    except OSError:
        pass
    return out


def mark_checked(country, date):
    """After the AI step: record the jobs the AI settled as checked (skipped for 30 days). Returns how many.
    Two-pass run: the finalists + jobs the quick pass scored below 2.5. Jobs it scored 2.5+ that didn't make
    the finalists stay open, so they get another chance tomorrow. One-pass run: the whole shortlist."""
    d = C.path("data", "shortlist")

    def _jobs(name):
        try:
            with open(os.path.join(d, name), encoding="utf-8") as f:
                return json.load(f).get("jobs", [])
        except (OSError, ValueError):
            return None

    final = _jobs(f"{date}-{country}-final.json")
    if final is None:  # no two-pass run: the careful step read the whole shortlist
        jobs = _jobs(f"{date}-{country}.json")
        if jobs is None:
            return 0
    else:  # two-pass: the finalists were checked carefully; clear "no" from the quick pass is settled too
        quick = _jobs(f"{date}-{country}-quick.json") or []
        jobs = final + [q for q in quick if isinstance(q.get("score"), (int, float)) and q["score"] < 2.5]
    have = load_checked(dt.date.fromisoformat(date))
    n = 0
    os.makedirs(os.path.dirname(checked_path()), exist_ok=True)
    with open(checked_path(), "a", encoding="utf-8") as f:
        for j in jobs:
            u = norm_url(j.get("url"))
            if u and u not in have:
                f.write(json.dumps({"url": u, "date": date, "country": country,
                                    "title": j.get("title"), "company": j.get("company")}, ensure_ascii=False) + "\n")
                have.add(u)
                n += 1
    return n


# ── finalists: merge the quick (cheap-model) scores and keep the best N for the careful AI step ──
def finalists(country, date, n=30):
    """Read data/shortlist/<date>-<country>.json (+ <date>-<country>-quick.json from the quick pass) and write
    <date>-<country>-final.json with the best n. Jobs the quick pass didn't score keep their place by prescore.
    Without a quick file, the top n by prescore are kept (the run still works if the quick pass failed).
    Returns (kept, used_quick)."""
    d = C.path("data", "shortlist")
    try:
        with open(os.path.join(d, f"{date}-{country}.json"), encoding="utf-8") as f:
            sl = json.load(f)
    except (OSError, ValueError):
        return 0, False
    jobs = sl.get("jobs", [])
    quick = {}
    try:
        with open(os.path.join(d, f"{date}-{country}-quick.json"), encoding="utf-8") as f:
            for q in json.load(f).get("jobs", []):
                try:
                    quick[norm_url(q.get("url"))] = q
                except (TypeError, AttributeError):
                    continue
    except (OSError, ValueError):
        pass
    used = bool(quick)

    def key(j):
        q = quick.get(norm_url(j.get("url")))
        qs = q.get("score") if q else None
        qs = float(qs) if isinstance(qs, (int, float)) else -1.0  # unscored → after the scored ones
        return (qs, j.get("prescore", 0))

    out = []
    for j in sorted(jobs, key=key, reverse=True):
        q = quick.get(norm_url(j.get("url")))
        if q and isinstance(q.get("score"), (int, float)) and q["score"] < 2.5:
            continue  # the quick pass said clearly no
        if q:
            j = dict(j, quick_score=q.get("score"), quick_flags=q.get("flags") or [], quick_why=q.get("why") or "")
        out.append(j)
        if len(out) >= n:
            break
    meta = dict(sl.get("meta", {}), finalists=len(out), quick_scored=len(quick), from_quick=used)
    with open(os.path.join(d, f"{date}-{country}-final.json"), "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "jobs": out}, f, ensure_ascii=False, indent=1)
    return len(out), used


# ── quick-pass resume helpers ────────────────────────────────────────────
def _shortlist_paths(country, date):
    d = C.path("data", "shortlist")
    return {
        "dir": d,
        "shortlist": os.path.join(d, f"{date}-{country}.json"),
        "full": os.path.join(d, f"{date}-{country}.full.json"),
        "quick": os.path.join(d, f"{date}-{country}-quick.json"),
        "partial": os.path.join(d, f"{date}-{country}-quick.partial.json"),
    }


def _restore_full_shortlist(paths):
    if os.path.exists(paths["full"]):
        os.replace(paths["full"], paths["shortlist"])


def _load_quick_map(path):
    out = {}
    try:
        with open(path, encoding="utf-8") as f:
            jobs = json.load(f).get("jobs", [])
    except (OSError, ValueError, AttributeError):
        return out
    if not isinstance(jobs, list):
        return out
    for q in jobs:
        if isinstance(q, dict) and q.get("url"):
            out[norm_url(q["url"])] = q
    return out


def prepare_quick_resume(country, date):
    """Inspect shortlist + quick output for same-day resume.

    Returns (status, have, total):
      - ('complete', have, total): quick pass already scored all shortlist jobs (or shortlist empty).
      - ('partial', have, total): quick pass scored some jobs; saves partial + writes only remaining jobs to shortlist.
      - ('missing', 0, total): no valid quick scores yet.
    """
    paths = _shortlist_paths(country, date)
    _restore_full_shortlist(paths)
    try:
        with open(paths["shortlist"], encoding="utf-8") as f:
            sl = json.load(f)
    except (OSError, ValueError):
        return "missing", 0, 0
    jobs = sl.get("jobs", [])
    total = len(jobs)
    if total == 0:
        return "complete", 0, 0
    quick_map = _load_quick_map(paths["quick"])
    if os.path.exists(paths["partial"]):
        # Combine any previously saved partial with newer quick scores
        prev = _load_quick_map(paths["partial"])
        prev.update(quick_map)
        quick_map = prev
    if not quick_map:
        return "missing", 0, total

    remaining = [j for j in jobs if norm_url(j.get("url")) not in quick_map]
    have = total - len(remaining)
    if not remaining:
        if os.path.exists(paths["partial"]):
            merge_quick_scores(country, date)
        return "complete", total, total
    if have == 0:
        return "missing", 0, total

    os.makedirs(paths["dir"], exist_ok=True)
    with open(paths["partial"], "w", encoding="utf-8") as f:
        json.dump({"model_pass": "quick", "date": date, "country": country,
                   "jobs": list(quick_map.values())}, f, ensure_ascii=False, indent=1)
    shutil_copy = False
    try:
        with open(paths["full"], "w", encoding="utf-8") as f:
            json.dump(sl, f, ensure_ascii=False, indent=1)
        shutil_copy = True
    except OSError:
        pass
    if shutil_copy:
        meta = dict(sl.get("meta", {}), resume_remaining=len(remaining), resume_total=total)
        with open(paths["shortlist"], "w", encoding="utf-8") as f:
            json.dump({"meta": meta, "jobs": remaining}, f, ensure_ascii=False, indent=1)
    return "partial", have, total


def merge_quick_scores(country, date):
    """Merge partial quick scores + new quick scores and restore the full shortlist."""
    paths = _shortlist_paths(country, date)
    _restore_full_shortlist(paths)
    merged = _load_quick_map(paths["partial"])
    merged.update(_load_quick_map(paths["quick"]))
    try:
        with open(paths["shortlist"], encoding="utf-8") as f:
            sl_jobs = json.load(f).get("jobs", [])
    except (OSError, ValueError):
        sl_jobs = []
    ordered = []
    seen = set()
    for j in sl_jobs:
        u = norm_url(j.get("url"))
        if u in merged and u not in seen:
            ordered.append(merged[u])
            seen.add(u)
    for u, q in merged.items():
        if u not in seen:
            ordered.append(q)
    with open(paths["quick"], "w", encoding="utf-8") as f:
        json.dump({"model_pass": "quick", "date": date, "country": country, "jobs": ordered},
                  f, ensure_ascii=False, indent=1)
    try:
        os.remove(paths["partial"])
    except OSError:
        pass
    return len(ordered)


# ── CLI ──────────────────────────────────────────────────────────────────
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--country", required=True)
    ap.add_argument("--top", type=int, default=int(os.environ.get("PRESCORE_TOP") or 100))
    ap.add_argument("--finalists", type=int, metavar="N",
                    help="after the quick pass: keep the best N (merging <date>-<country>-quick.json) → -final.json")
    ap.add_argument("--mark-checked", action="store_true",
                    help="after the AI step: record today's shortlist as checked (skipped for 30 days)")
    ap.add_argument("--quick-status", action="store_true",
                    help="check if quick scoring is complete/partial/missing and stage remaining jobs for resume")
    ap.add_argument("--merge-quick", action="store_true",
                    help="merge partial quick scores with newly scored ones and restore full shortlist")
    ap.add_argument("--date", default=dt.datetime.utcnow().date().isoformat())
    a = ap.parse_args(argv)
    if a.quick_status:
        st, have, total = prepare_quick_resume(a.country, a.date)
        print(f"quick-status {a.country} {a.date}: {st} ({have}/{total})")
        return 0 if st == "complete" else (2 if st == "partial" else 1)
    if a.merge_quick:
        n = merge_quick_scores(a.country, a.date)
        print(f"merge-quick {a.country} {a.date}: merged {n} quick score(s)")
        return 0
    if a.finalists:
        _restore_full_shortlist(_shortlist_paths(a.country, a.date))
        n, used = finalists(a.country, a.date, a.finalists)
        print(f"prescore {a.country} {a.date}: {n} finalist(s) for the careful AI step "
              f"({'ranked by the quick pass' if used else 'no quick scores — ranked by prescore'})")
        return 0
    if a.mark_checked:
        _restore_full_shortlist(_shortlist_paths(a.country, a.date))
        n = mark_checked(a.country, a.date)
        print(f"prescore {a.country} {a.date}: marked {n} job(s) as checked by the AI")
        return 0

    cfg = C.country_cfg(a.country)
    resume = ""
    rp = C.path("data", "resume.md")
    if os.path.exists(rp):
        with open(rp, encoding="utf-8") as f:
            resume = f.read()
    skills = resume_skills(resume)
    mine = my_years(resume) if resume else None
    roles, kws = C.target_roles(), C.title_keywords()
    ctx = {
        "seen": {norm_url(u) for u in C.tracker_urls()},
        "checked": load_checked(dt.date.fromisoformat(a.date)),
        "words": cfg.get("location_keywords", []), "roles": roles, "keywords": kws,
        "dealbreakers": [d.lower() for d in FIXED_DEALBREAKERS + C.profile_list("dealbreakers")],
        "blacklist": _blacklist(), "my_years": mine,
        "country": a.country, "strict_remote": True,
    }

    files = sorted(glob.glob(C.path("data", "runs", f"{a.date}-*{a.country}*.json")))
    found, dropped, kept, seen_urls, seen_ct = 0, {}, [], set(), set()
    for fp in files:
        try:
            with open(fp, encoding="utf-8") as f:
                jobs = json.load(f).get("jobs", [])
        except (OSError, ValueError):
            continue
        for job in jobs:
            found += 1
            key = (norm_url(job.get("url")), ((job.get("company") or "").strip().lower(),
                                              (job.get("title") or "").strip().lower()))
            if (key[0] and key[0] in seen_urls) or key[1] in seen_ct:
                dropped["duplicate"] = dropped.get("duplicate", 0) + 1
                continue
            why = gate(job, ctx)
            if why:
                dropped[why] = dropped.get(why, 0) + 1
                continue
            seen_urls.add(key[0])           # only kept jobs register, so a gated-out twin never hides a valid one
            seen_ct.add(key[1])
            kept.append(dict(job, prescore=score(job, skills, roles, kws, mine)))
    kept.sort(key=lambda j: j["prescore"], reverse=True)
    top = kept[:a.top]
    out_dir = C.path("data", "shortlist")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, f"{a.date}-{a.country}.json")
    meta = {"country": a.country, "date": a.date, "found": found, "dropped": dropped,
            "kept": len(kept), "top": len(top)}
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "jobs": top}, f, ensure_ascii=False, indent=1)
    drops = " ".join(f"{k}={v}" for k, v in sorted(dropped.items())) or "none"
    print(f"prescore {a.country} {a.date}: found={found} dropped[{drops}] kept={len(kept)} "
          f"top={len(top)} -> {os.path.relpath(out, C.ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
