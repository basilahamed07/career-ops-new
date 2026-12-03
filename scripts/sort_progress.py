#!/usr/bin/env python3
"""
sort_progress.py — show how far the company sort has got, in plain words.

    python3 scripts/sort_progress.py            # show once
    watch -n 30 python3 scripts/sort_progress.py   # refresh every 30 seconds (Ctrl+C to stop)

Reads data/registry/sort-state.json (saved every 250 companies), so numbers move in steps.
"""
import collections
import datetime as dt
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

STATE = C.path("data", "registry", "sort-state.json")
COMPANIES = C.path("data", "registry", "companies.jsonl")
MARK = C.path("data", "registry", ".progress-mark.json")


def main():
    total = 0
    with open(COMPANIES, encoding="utf-8") as f:
        for line in f:
            if line.strip() and json.loads(line).get("readable"):
                total += 1
    with open(STATE, encoding="utf-8") as f:
        state = json.load(f)
    rows = state.get("companies", state)
    done = len(rows)
    results = collections.Counter(r.get("result", "failed") for r in rows.values())
    countries = collections.Counter(c for r in rows.values() for c in (r.get("countries") or []))

    # speed: compare with the last time this command ran
    now = dt.datetime.now().timestamp()
    speed = None
    try:
        with open(MARK) as f:
            m = json.load(f)
        if done > m["done"] and now > m["t"]:
            speed = (done - m["done"]) / ((now - m["t"]) / 60)
    except (OSError, ValueError, KeyError):
        pass
    if speed is None or speed <= 0:
        try:
            with open(MARK) as f:
                m = json.load(f)
        except (OSError, ValueError):
            m = {}
        if m.get("done") != done:
            with open(MARK, "w") as f:
                json.dump({"done": done, "t": now}, f)
    else:
        with open(MARK, "w") as f:
            json.dump({"done": done, "t": now}, f)

    running = subprocess.run(["pgrep", "-f", r"^\S*python3? \S*sort_registry\.py"], capture_output=True, text=True).stdout.split()
    pct = 100 * done / total if total else 0
    bar = "#" * int(pct // 5) + "-" * (20 - int(pct // 5))

    print("Company sort")
    print(f"  Running now : {'yes' if running else 'no'}")
    print(f"  Progress    : [{bar}] {pct:.1f}%  ({done:,} of {total:,} companies)")
    if speed:
        left = (total - done) / speed
        finish = dt.datetime.now() + dt.timedelta(minutes=left)
        print(f"  Speed       : about {speed:,.0f} companies a minute")
        print(f"  Time left   : about {int(left // 60)} h {int(left % 60)} min (finish around {finish:%H:%M})")
    else:
        print("  Speed       : run this again in a minute to see the speed")
    print()
    print("  What it found so far:")
    print(f"    hiring in a country we cover : {results.get('countries', 0):,}")
    print(f"    only 'Remote' / no place     : {results.get('unknown', 0):,}   (still checked daily)")
    other = 0
    try:
        with open(C.path("data", "registry", "by-country", "_other.txt"), encoding="utf-8") as f:
            other = sum(1 for line in f if line.strip() and not line.startswith("#"))
    except OSError:
        pass
    print(f"    also hiring in countries we don't cover: {other:,}   (list: _other)")
    print(f"    no open jobs right now       : {results.get('dormant', 0):,}")
    print(f"    could not load (retried later): {results.get('failed', 0):,}")
    if countries:
        print()
        print("  Companies per country (top 10):")
        for c, n in countries.most_common(10):
            print(f"    {c:<12} {n:,}")


if __name__ == "__main__":
    main()
