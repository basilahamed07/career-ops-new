#!/usr/bin/env python3
"""
run_apify.py — run the job-board scrapers for ONE country and save normalised jobs.

Standard library only (no pip install). Needs an Apify API token:
    export APIFY_TOKEN=apify_api_xxx          (macOS / Linux)
    setx APIFY_TOKEN apify_api_xxx            (Windows, then reopen the terminal)

Examples:
    python scripts/run_apify.py --country singapore --dry-run     # plan + cost only, no spend
    python scripts/run_apify.py --country uae --my-years 2
    python scripts/run_apify.py --country india --only naukri,linkedin

Output: data/runs/<YYYY-MM-DD>-<country>.json  ->  the agent then runs Steps 3-9 of
modes/daily-search.md on that file (gates, score, cards).
"""
import argparse
import datetime as dt
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import apify_keys as AK

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = "https://api.apify.com/v2/acts/{actor}/run-sync-get-dataset-items"


# ── reading the kit's files ──────────────────────────────────────────────
def json_block(path):
    """Return the first ```json block of a Markdown file as a dict."""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    m = re.search(r"```json\s*(\{.*?\})\s*```", text, re.S)
    if not m:
        sys.exit(f"No ```json block found in {path}")
    return json.loads(m.group(1))


def read_profile():
    """Tiny reader for the few profile.yml values the script needs (no PyYAML)."""
    path = os.path.join(ROOT, "config", "profile.yml")
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()
    roles, in_roles, cap = [], False, 0.25
    for line in lines:
        if line.startswith("target_roles:"):
            in_roles = True
            continue
        if in_roles:
            m = re.match(r'\s+-\s+"?([^"#]+?)"?\s*(#.*)?$', line)
            if m:
                roles.append(m.group(1).strip())
                continue
            if line.strip() and not line.startswith(" "):
                in_roles = False
        m = re.match(r"cost_cap_usd_per_run:\s*([0-9.]+)", line)
        if m:
            cap = float(m.group(1))
    return roles, cap


def tracker_urls():
    path = os.path.join(ROOT, "data", "tracker.md")
    if not os.path.exists(path):
        return set()
    with open(path, encoding="utf-8") as f:
        return set(re.findall(r"https?://[^\s|)]+", f.read()))


# ── planning ─────────────────────────────────────────────────────────────
def window_days(country_cfg, today):
    if today.weekday() == 0:  # Monday
        return int(country_cfg.get("monday_window_days", 3))
    return int(country_cfg.get("weekday_window_days", 1))


def runs_for(p, n_keywords):
    return n_keywords if p.get("per_keyword_runs") else 1


def cost(p, n_keywords):
    return runs_for(p, n_keywords) * p["start_fee_usd"] + p["max_items"] * p["per_result_usd"]


def fit_budget(providers, n_keywords, budget):
    """Shrink the most expensive sources' max_items until the plan fits the budget."""
    for _ in range(200):
        total = sum(cost(p, n_keywords) for p in providers)
        if total <= budget:
            return total
        worst = max(providers, key=lambda p: p["max_items"] * p["per_result_usd"])
        if worst["max_items"] <= 5:
            break
        worst["max_items"] = max(5, int(worst["max_items"] * 0.8))
    return sum(cost(p, n_keywords) for p in providers)


def dedupe_keywords(items):
    out, seen = [], set()
    for raw in items:
        s = (raw or "").strip()
        low = s.lower()
        if s and low not in seen:
            seen.add(low)
            out.append(s)
    return out


def select_kw_runs(p, keywords, budget_share):
    """Pick keywords to run for a provider without exceeding its start-fee budget."""
    if not p.get("per_keyword_runs"):
        return [keywords[0]]
    fee = float(p.get("start_fee_usd") or 0)
    if fee <= 0 or budget_share <= 0:
        return list(keywords)
    max_runs = max(1, int(budget_share // fee))
    return list(keywords[:max_runs])


def days_enum(p, days):
    dm = p.get("days_map") or {}
    if not dm:
        return days
    keys = sorted(int(k) for k in dm)
    pick = next((k for k in keys if k >= days), keys[-1])
    return dm[str(pick)]


def fill(value, ctx):
    """Replace {{placeholders}} recursively. An exact-match placeholder keeps its type."""
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            filled = fill(v, ctx)
            if filled is not None:
                out[k] = filled
        return out
    if isinstance(value, list):
        return [fill(v, ctx) for v in value]
    if isinstance(value, str):
        m = re.fullmatch(r"\{\{(\w+)\}\}", value)
        if m:
            return ctx.get(m.group(1))  # None -> key dropped
        return re.sub(r"\{\{(\w+)\}\}", lambda mm: str(ctx.get(mm.group(1), "")), value)
    return value


# ── running ──────────────────────────────────────────────────────────────
def call_actor(actor, payload, token, max_charge):
    url = API.format(actor=actor.replace("/", "~")) + "?" + urllib.parse.urlencode(
        {"token": token, "timeout": 280, "maxTotalChargeUsd": f"{max_charge:.3f}"}
    )
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=300) as r:
        data = json.loads(r.read().decode())
    return data if isinstance(data, list) else data.get("items", [])


# ── normalising ──────────────────────────────────────────────────────────
FIELDS = {
    "title": ["title", "jobTitle", "positionName", "position", "name", "designation"],
    "company": ["company", "companyName", "company.name", "employer", "employerName",
                "hiringOrganization.name", "postedBy.name"],
    "location": ["location", "jobLocation", "locations", "city", "place", "formattedLocation"],
    "url": ["url", "jobUrl", "link", "jobLink", "applyUrl", "applyLink", "portalUrl",
            "detailsPageUrl", "jdURL", "externalApplyLink"],
    "posted_at": ["postedAt", "datePosted", "datePublished", "postedDate", "publishedAt", "createdDate",
                  "createdAt", "listingDate", "postingDate", "date"],
    "salary_text": ["salary", "salaryText", "salaryRange", "salaryDetail", "baseSalary",
                    "compensation", "salaryInfo", "ctc"],
    "years_text": ["experience", "experienceText", "experienceRange", "experienceYears",
                   "minimumExperience", "yearsOfExperience"],
    "job_type": ["jobType", "employmentType", "workType", "contractType"],
    "description": ["description", "descriptionText", "jobDescription", "descriptionPlain",
                    "snippet", "teaser"],
}


def get_path(item, path):
    cur = item
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def dict_text(d):
    """Turn a nested object (employer, location, salary, description) into plain text."""
    for k in ("name", "text", "label", "formatted", "displayName"):
        if isinstance(d.get(k), str) and d[k].strip():
            return d[k]
    place = [d.get(k) for k in ("city", "region", "state", "countryName", "country") if isinstance(d.get(k), str)]
    if place:
        return ", ".join(dict.fromkeys(place))
    lo, hi = d.get("min"), d.get("max")
    if lo is not None or hi is not None:
        rng = f"{lo}–{hi}" if lo is not None and hi is not None and lo != hi else str(lo if lo is not None else hi)
        unit = d.get("unitOfWork") or d.get("period") or d.get("unit") or ""
        return " ".join(x for x in (d.get("currencyCode") or d.get("currency") or "", rng, f"/ {unit.lower()}" if unit else "") if x)
    return ""


def as_text(v, limit=None):
    if v is None:
        return ""
    if isinstance(v, dict):
        v = dict_text(v)
    elif isinstance(v, list):
        v = ", ".join(dict_text(x) if isinstance(x, dict) else str(x) for x in v)
    s = re.sub(r"<[^>]+>", " ", str(v))
    s = re.sub(r"\s+", " ", s).strip()
    return s[:limit] if limit else s


def normalise(item, source):
    job = {"source": source}
    for field, keys in FIELDS.items():
        job[field] = ""
        for k in keys:  # first key that yields non-empty text wins
            text = as_text(get_path(item, k), 4000 if field == "description" else 300)
            if text:
                job[field] = text
                break
    if job["url"] and job["url"].startswith("/"):
        job["url"] = ""  # relative links are not usable apply links
    return job


# ── main ─────────────────────────────────────────────────────────────────
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--country", required=True)
    ap.add_argument("--keywords", help="comma-separated; default: target_roles in config/profile.yml")
    ap.add_argument("--keywords-file", help="newline/JSON file of keywords (merged with --keywords)")
    ap.add_argument("--out-dir", help="output directory for the run JSON (default: data/runs)")
    ap.add_argument("--my-years", type=int, help="candidate years from the resume (optional)")
    ap.add_argument("--window-days", type=int, help="override the run window")
    ap.add_argument("--only", help="comma-separated provider ids to run")
    ap.add_argument("--dry-run", action="store_true", help="show plan and cost, call nothing")
    a = ap.parse_args()

    today = dt.date.today()
    country_cfg = json_block(os.path.join(ROOT, "countries", f"{a.country}.md"))
    roles, cap = read_profile()
    kw_raw = []
    if a.keywords:
        kw_raw.extend(a.keywords.split(","))
    if a.keywords_file and os.path.exists(a.keywords_file):
        with open(a.keywords_file, encoding="utf-8") as f:
            txt = f.read().strip()
        if txt.startswith("["):
            try:
                kw_raw.extend(json.loads(txt))
            except ValueError:
                kw_raw.extend(txt.splitlines())
        else:
            kw_raw.extend(txt.splitlines())
    keywords = dedupe_keywords(kw_raw) if kw_raw else dedupe_keywords(roles)
    if not keywords:
        sys.exit("No keywords: set target_roles in config/profile.yml or pass --keywords")
    days = a.window_days or window_days(country_cfg, today)

    ids = country_cfg["sources"]
    if a.only:
        wanted = {s.strip() for s in a.only.split(",")}
        ids = [i for i in ids if i in wanted]
    providers = [json_block(os.path.join(ROOT, "providers", f"{i}.md")) for i in ids]
    effective_cap = cap * 0.9
    total = fit_budget(providers, len(keywords), effective_cap)

    print(f"Country: {a.country} · window: {days} day(s) · keywords: {', '.join(keywords)}")
    for p in providers:
        print(f"  {p['id']:<16} max_items={p['max_items']:<4} ~${cost(p, len(keywords)):.3f}")
    print(f"Planned cost: ${total:.3f} (cap ${cap:.2f}, 10% kept as headroom)")
    if a.dry_run:
        return

    tokens = AK.load_tokens()
    if not tokens:
        sys.exit("Set APIFY_TOKENS or APIFY_TOKEN first (see the top of this file).")

    seen = tracker_urls()
    jobs, status, keys_used = [], {}, []
    base_ctx = {
        "keywords_list": keywords,
        "keywords_or": " OR ".join(f'"{k}"' for k in keywords),
        "keywords_csv": ", ".join(keywords),
        "keywords_json_string": json.dumps(keywords),
        "days": days,
        "from_date": (today - dt.timedelta(days=days)).isoformat(),
        "my_years": a.my_years,
    }
    per_provider_cap = effective_cap / max(1, len(providers))
    for p in providers:
        kw_runs = select_kw_runs(p, keywords, per_provider_cap)
        runs = len(kw_runs)
        per_run = max(1, p["max_items"] // runs)
        if p.get("limit_is_per_keyword"):
            per_run = max(1, p["max_items"] // len(kw_runs))
        got = 0
        try:
            for kw in kw_runs:
                ctx = dict(base_ctx, keyword=kw, max_items=per_run, days_enum=days_enum(p, days))
                payload = fill(p["input"], ctx)
                payload.update(p.get("countries", {}).get(a.country, {}))
                budget = p["start_fee_usd"] + per_run * p["per_result_usd"] * 1.2 + 0.005
                items, used_label = AK.call_with_rotation(
                    lambda tok: call_actor(p["actor"], payload, tok, budget),
                    tokens=tokens,
                    on_log=print,
                )
                if used_label not in keys_used:
                    keys_used.append(used_label)
                for item in items:
                    jobs.append(normalise(item, p["id"]))
                    got += 1
            status[p["id"]] = f"ok ({got})"
        except (urllib.error.URLError, TimeoutError, ValueError, RuntimeError) as e:
            status[p["id"]] = f"failed: {e}"
        print(f"  {p['id']:<16} {status[p['id']]}")

    unique, urls = [], set()
    dropped_seen = dropped_nolink = 0
    for j in jobs:
        if not j["url"]:
            dropped_nolink += 1
            continue
        if j["url"] in seen:
            dropped_seen += 1
            continue
        if j["url"] in urls:
            continue
        urls.add(j["url"])
        unique.append(j)

    out_dir = a.out_dir or os.path.join(ROOT, "data", "runs")
    os.makedirs(out_dir, exist_ok=True)
    run_day = os.environ.get("RUN_DATE") or today.isoformat()   # one date for the whole daily run
    out = os.path.join(out_dir, f"{run_day}-{a.country}.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump({
            "meta": {"country": a.country, "date": run_day, "window_days": days,
                     "keywords": keywords, "planned_cost_usd": round(total, 3),
                     "sources": status, "apify_keys_used": keys_used,
                     "found": len(jobs), "dropped_seen": dropped_seen,
                     "dropped_no_link": dropped_nolink, "kept": len(unique)},
            "jobs": unique,
        }, f, ensure_ascii=False, indent=1)
    print(f"Saved {len(unique)} jobs -> {os.path.relpath(out, ROOT)}")
    print("Next: ask the agent to run Steps 3-9 of modes/daily-search.md on this file.")


if __name__ == "__main__":
    main()
