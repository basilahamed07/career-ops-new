#!/usr/bin/env python3
"""
sponsor_check.py — does this employer sponsor work visas? (official government lists)

UK  : Home Office "Register of licensed sponsors: workers" (downloaded automatically
      from GOV.UK and cached for 7 days). Answers: does the company hold a licence
      for the Skilled Worker route?
USA : USCIS H-1B Employer Data Hub export (download the CSV yourself from
      https://www.uscis.gov/tools/reports-and-studies/h-1b-employer-data-hub and pass
      it with --register). Answers: has the company had H-1B petitions approved?

Examples:
    python scripts/sponsor_check.py --country uk --company "Wayve" --company "Monzo"
    python scripts/sponsor_check.py --country uk --run data/runs/2026-11-17-uk.json
    python scripts/sponsor_check.py --country usa --register ~/Downloads/h1b_datahubexport-2025.csv --company "Stripe"

READ THIS: "not-found" means UNCONFIRMED, never "does not sponsor".
Registers list LEGAL names ("Wayve Technologies Ltd"), job posts use brand names
("Wayve"), and UK subsidiaries often hire under a parent's licence. Always check the
register page by hand before ruling a company out.
"""
import argparse
import csv
import datetime as dt
import io
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

FETCH = C.http  # replaced in tests
UK_API = "https://www.gov.uk/api/content/government/publications/register-of-licensed-sponsors-workers"
UK_PAGE = "https://www.gov.uk/government/publications/register-of-licensed-sponsors-workers"
US_PAGE = "https://www.uscis.gov/tools/reports-and-studies/h-1b-employer-data-hub"
CACHE = C.path("data", "cache")

LEGAL_SUFFIXES = {
    "ltd", "limited", "plc", "llp", "lp", "inc", "incorporated", "llc", "corp", "corporation", "co", "company",
    "gmbh", "ag", "se", "bv", "nv", "sa", "sas", "srl", "pte", "pvt", "private", "pty", "the", "uk", "us", "usa",
    "holdings", "group", "international",
}


def norm_tokens(name):
    s = re.sub(r"\(.*?\)", " ", (name or "").lower())
    s = s.replace("&", " and ")
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    return [t for t in s.split() if t not in LEGAL_SUFFIXES]


# ── UK register ──────────────────────────────────────────────────────────
def uk_register_csv(max_age_days=7):
    os.makedirs(CACHE, exist_ok=True)
    cache_csv = os.path.join(CACHE, "uk-sponsor-register.csv")
    if os.path.exists(cache_csv):
        age = (dt.datetime.now().timestamp() - os.path.getmtime(cache_csv)) / 86400
        if age < max_age_days:
            with open(cache_csv, encoding="utf-8") as f:
                return f.read(), "cache"
    meta = json.loads(FETCH(UK_API))
    attachments = (meta.get("details") or {}).get("attachments") or []
    csv_url = next((a.get("url") for a in attachments if str(a.get("url", "")).lower().endswith(".csv")), None)
    if not csv_url:
        sys.exit(f"Couldn't find the register CSV on GOV.UK. Download it from {UK_PAGE} and pass --register.")
    text = FETCH(csv_url, headers={"Accept": "text/csv"})
    with open(cache_csv, "w", encoding="utf-8") as f:
        f.write(text)
    return text, csv_url


def parse_uk(text):
    rows = list(csv.reader(io.StringIO(text)))
    header = [h.strip().lower() for h in rows[0]]

    def col(*names):
        return next((i for i, h in enumerate(header) if h in names), None)
    c_name = col("organisation name", "organization name", "name")
    c_town = col("town/city", "town", "city")
    c_rating = col("type & rating", "type and rating", "tier & rating")
    c_route = col("route", "sub tier", "sub-tier")
    if c_name is None:
        sys.exit(f"Register CSV has no organisation-name column (header: {rows[0]})")
    orgs = {}
    for r in rows[1:]:
        if len(r) <= c_name or not r[c_name].strip():
            continue
        name = re.sub(r"\s+", " ", r[c_name]).strip()
        o = orgs.setdefault(name.lower(), {"name": name, "town": "", "routes": set(), "ratings": set()})
        if c_town is not None and len(r) > c_town:
            o["town"] = o["town"] or r[c_town].strip()
        if c_route is not None and len(r) > c_route and r[c_route].strip():
            o["routes"].add(r[c_route].strip())
        if c_rating is not None and len(r) > c_rating and r[c_rating].strip():
            o["ratings"].add(r[c_rating].strip())
    return list(orgs.values())


# ── US H-1B data hub ─────────────────────────────────────────────────────
def parse_us(text):
    rows = list(csv.reader(io.StringIO(text.lstrip("﻿"))))
    header = [h.strip().lower() for h in rows[0]]
    c_name = next((i for i, h in enumerate(header) if "employer" in h and "name" in h), None) \
        or next((i for i, h in enumerate(header) if "employer" in h), None)
    c_city = next((i for i, h in enumerate(header) if "city" in h), None)
    c_year = next((i for i, h in enumerate(header) if "fiscal" in h or h == "year"), None)
    c_appr = [i for i, h in enumerate(header) if "approv" in h]
    if c_name is None:
        sys.exit(f"H-1B CSV has no employer-name column (header: {rows[0]})")
    orgs = {}
    for r in rows[1:]:
        if len(r) <= c_name or not r[c_name].strip():
            continue
        name = re.sub(r"\s+", " ", r[c_name]).strip()
        o = orgs.setdefault(name.lower(), {"name": name, "town": "", "approvals": 0, "years": set()})
        if c_city is not None and len(r) > c_city:
            o["town"] = o["town"] or r[c_city].strip()
        if c_year is not None and len(r) > c_year:
            o["years"].add(r[c_year].strip())
        for i in c_appr:
            try:
                o["approvals"] += int(float((r[i] or "0").replace(",", "")))
            except (ValueError, IndexError):
                pass
    return list(orgs.values())


# ── matching ─────────────────────────────────────────────────────────────
def match(company, orgs):
    q = norm_tokens(company)
    if not q:
        return "not-found", []
    exact = [o for o in orgs if norm_tokens(o["name"]) == q]
    if exact:
        return "match", exact
    prefix = [o for o in orgs if norm_tokens(o["name"])[:len(q)] == q]
    if len(prefix) == 1:
        return "likely", prefix
    if prefix:
        return "ambiguous", prefix[:6]
    contains = [o for o in orgs if len(q[0]) >= 4 and all(t in norm_tokens(o["name"]) for t in q)]
    if contains:
        return "ambiguous", contains[:6]
    return "not-found", []


def verdict_uk(company, orgs):
    kind, hits = match(company, orgs)
    if kind == "not-found":
        return {"company": company, "verdict": "not-found",
                "text": f"Not found on the UK register (UNCONFIRMED — check the legal name at {UK_PAGE})"}
    lines = []
    for o in hits:
        sw = any("skilled worker" in r.lower() for r in o["routes"])
        lines.append(f"{o['name']} ({o['town'] or '?'}) — routes: {', '.join(sorted(o['routes'])) or '?'}"
                     f" — {'Skilled Worker ✅' if sw else 'no Skilled Worker route ⚠️'}")
    label = {"match": "licensed", "likely": "likely licensed", "ambiguous": "ambiguous — pick the right entity"}[kind]
    return {"company": company, "verdict": label, "entities": lines}


def verdict_us(company, orgs):
    kind, hits = match(company, orgs)
    if kind == "not-found":
        return {"company": company, "verdict": "not-found",
                "text": "No H-1B approvals found in this file (UNCONFIRMED — try the legal name, or another year's file)"}
    lines = [f"{o['name']} ({o['town'] or '?'}) — {o['approvals']} approvals"
             f"{' in FY ' + ', '.join(sorted(y for y in o['years'] if y)) if o['years'] else ''}" for o in hits]
    label = {"match": "H-1B filer", "likely": "likely H-1B filer", "ambiguous": "ambiguous — pick the right entity"}[kind]
    return {"company": company, "verdict": label, "entities": lines}


def companies_from_run(run_path):
    with open(run_path, encoding="utf-8") as f:
        data = json.load(f)
    return sorted({j.get("company", "").strip() for j in data.get("jobs", []) if j.get("company")})


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--country", required=True, choices=["uk", "usa"])
    ap.add_argument("--company", action="append", default=[], help="company name (repeatable)")
    ap.add_argument("--run", help="check every company in a data/runs/*.json file")
    ap.add_argument("--register", help="local register CSV (required for usa; optional for uk)")
    ap.add_argument("--json", action="store_true", help="print JSON")
    a = ap.parse_args()

    names = list(a.company)
    if a.run:
        names += companies_from_run(a.run)
    if not names:
        sys.exit("Give --company NAME or --run FILE.")

    if a.register:
        with open(os.path.expanduser(a.register), encoding="utf-8", errors="replace") as f:
            text, source = f.read(), a.register
    elif a.country == "uk":
        text, source = uk_register_csv()
    else:
        sys.exit(f"For the USA, download the H-1B CSV from {US_PAGE} and pass --register <file>.")

    orgs = parse_uk(text) if a.country == "uk" else parse_us(text)
    check = verdict_uk if a.country == "uk" else verdict_us
    results = [check(n, orgs) for n in names]
    if a.json:
        print(json.dumps({"source": source, "results": results}, ensure_ascii=False, indent=1))
        return
    print(f"Register: {source} · {len(orgs)} organisations\n")
    for r in results:
        print(f"• {r['company']}: {r['verdict']}")
        for line in r.get("entities", []):
            print(f"    {line}")
        if r.get("text"):
            print(f"    {r['text']}")
    print("\n'not-found' = unconfirmed, never 'does not sponsor'.")


if __name__ == "__main__":
    main()
