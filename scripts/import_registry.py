#!/usr/bin/env python3
"""
import_registry.py — bring the open employer registry (about 43k companies with their careers page links)
into the kit as data: data/registry/companies.jsonl + data/registry/ATTRIBUTION.md.

Source: the employer registry published in the career-ops repository (github.com/career-ops-hq/career-ops),
data licensed CC BY 4.0. Data only — no code from that project is used or run.

- Reads employers/boards/<ats>/*.ndjson, either from a local copy of that repository (--from DIR) or by
  downloading them from GitHub at a pinned commit (default) into data/registry/raw/ (not committed).
- Keeps only: name, ats, careers_url, website, source, added. Rows the registry marks "retired" are left out.
- readable = the kit's own detect() knows the hiring system (the generic schema.org reader is NOT tried).
- Re-running it updates the list: new rows are added, changed rows refreshed, rows no longer in the source
  are kept. Sort results live in data/registry/sort-state.json, so they are never lost by a re-import.

    python3 scripts/import_registry.py                        # download at the pinned commit
    python3 scripts/import_registry.py --from /path/to/clone  # read a local copy
    python3 scripts/import_registry.py --recheck              # only re-run detect() on companies.jsonl
"""
import argparse
import datetime as dt
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

REPO = "career-ops-hq/career-ops"
PINNED_COMMIT = "0a5af57a4eef3e1cff5c0ea1df85f74c24f09717"
REG_DIR = C.path("data", "registry")
COMPANIES = os.path.join(REG_DIR, "companies.jsonl")
ATTRIBUTION = os.path.join(REG_DIR, "ATTRIBUTION.md")
RAW_DIR = os.path.join(REG_DIR, "raw")
FIELDS = ("name", "ats", "careers_url", "website", "source", "added", "readable")
FETCH = C.http  # replaced in tests


def _detect():
    import scan_careers as S  # looked up at call time, so readers added later count too
    return S.detect


# ── reading the source ───────────────────────────────────────────────────
def read_rows(src_dir):
    """Yield raw registry rows from <src_dir>/employers/boards/<ats>/*.ndjson (or <src_dir>/boards/…)."""
    base = src_dir
    for cand in (os.path.join(src_dir, "employers", "boards"), os.path.join(src_dir, "boards"), src_dir):
        if glob.glob(os.path.join(cand, "*", "*.ndjson")):
            base = cand
            break
    files = sorted(glob.glob(os.path.join(base, "*", "*.ndjson")))
    if not files:
        sys.exit(f"No employers/boards/<ats>/*.ndjson files found under {src_dir}")
    for fp in files:
        with open(fp, encoding="utf-8") as f:
            for n, line in enumerate(f, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    print(f"  skipped bad line {os.path.relpath(fp, base)}:{n}", file=sys.stderr)
                    continue
                if isinstance(row, dict):
                    yield row


def download(commit=PINNED_COMMIT, dest=RAW_DIR):
    """Download employers/boards/**.ndjson at one commit into data/registry/raw/. Returns that folder."""
    tree = json.loads(FETCH(f"https://api.github.com/repos/{REPO}/git/trees/{commit}?recursive=1",
                            headers={"Accept": "application/vnd.github+json"}))
    paths = [t["path"] for t in tree.get("tree", [])
             if t.get("type") == "blob" and t["path"].startswith("employers/boards/") and t["path"].endswith(".ndjson")]
    if not paths:
        sys.exit("No registry files found at that commit (GitHub API answer had none).")
    os.makedirs(dest, exist_ok=True)
    with open(os.path.join(dest, ".gitignore"), "w") as f:
        f.write("# downloaded registry files: not committed\n*\n")
    for i, p in enumerate(paths, 1):
        body = FETCH(f"https://raw.githubusercontent.com/{REPO}/{commit}/{p}", headers={"Accept": "text/plain"})
        out = os.path.join(dest, p)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "w", encoding="utf-8") as f:
            f.write(body)
        if i % 20 == 0 or i == len(paths):
            print(f"  downloaded {i}/{len(paths)} files")
    return dest


# ── building companies.jsonl ─────────────────────────────────────────────
def clean_row(raw, detect):
    url = (raw.get("careers_url") or "").strip()
    if not url.startswith("http"):
        return None
    ats, _ = detect(url)
    return {
        "name": C.clean_text(raw.get("name"), 120) or url,
        "ats": (raw.get("ats") or "").strip().lower(),
        "careers_url": url,
        "website": (raw.get("website") or "").strip(),
        "source": (raw.get("source") or "").strip(),
        "added": (raw.get("added") or "").strip(),
        "readable": bool(ats),
    }


def load_companies(path=COMPANIES):
    rows = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        rows.append(json.loads(line))
                    except ValueError:
                        continue
    return rows


def save_companies(rows, path=COMPANIES):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        for r in sorted(rows, key=lambda r: (r["ats"], r["careers_url"].lower())):
            f.write(json.dumps({k: r.get(k, "") for k in FIELDS}, ensure_ascii=False) + "\n")
    os.replace(tmp, path)


def merge(old_rows, raw_rows, detect):
    """Old rows kept unless the source now marks them retired; new ones added; changed ones refreshed."""
    by_url = {r["careers_url"]: r for r in old_rows if r.get("careers_url")}
    stats = {"source_rows": 0, "retired": 0, "added": 0, "updated": 0, "kept_old": 0, "bad": 0}
    seen = set()
    for raw in raw_rows:
        stats["source_rows"] += 1
        url = (raw.get("careers_url") or "").strip()
        if raw.get("retired"):
            stats["retired"] += 1
            by_url.pop(url, None)  # retired (e.g. removed at the employer's request): drop it
            seen.add(url)
            continue
        row = clean_row(raw, detect)
        if not row:
            stats["bad"] += 1
            continue
        seen.add(row["careers_url"])
        old = by_url.get(row["careers_url"])
        if old is None:
            stats["added"] += 1
        else:
            row["added"] = old.get("added") or row["added"]
            if any(old.get(k) != row[k] for k in FIELDS):
                stats["updated"] += 1
        by_url[row["careers_url"]] = row
    for url, r in by_url.items():
        if url not in seen:
            stats["kept_old"] += 1
            r["readable"] = bool(detect(url)[0])
    return list(by_url.values()), stats


def write_attribution(commit, rows, path=ATTRIBUTION, today=None):
    today = today or dt.date.today().isoformat()
    readable = sum(1 for r in rows if r.get("readable"))
    text = f"""# Attribution

Employer list from career-ops (github.com/career-ops-hq/career-ops), CC BY 4.0.

- Source: the employer registry in the career-ops repository, `employers/boards/<ats>/*.ndjson`
- Commit: `{commit}` (https://github.com/{REPO}/tree/{commit}/employers)
- Licence: Creative Commons Attribution 4.0 International (CC BY 4.0), https://creativecommons.org/licenses/by/4.0/
- Licensor and database maker (as named in the registry's LICENSE): Santiago Fernández de Valderrama.
  Contributors are credited in the registry's CHANGELOG.md.
- Imported: {today} · {len(rows)} companies ({readable} on hiring systems this kit can read today)

## Changes made to the data

- Only these fields are kept: `name`, `ats`, `careers_url`, `website`, `source`, `added`.
- Rows the registry marks as retired are left out.
- A `readable` field is added by this kit (true when the kit can read that hiring system).
- Countries are worked out by this kit from each company's open jobs (`scripts/sort_registry.py`);
  they are not part of the registry.

The career-ops name is used here only to credit the source. This kit is not affiliated with it.
"""
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def recheck(path=COMPANIES):
    detect = _detect()
    rows = load_companies(path)
    before = sum(1 for r in rows if r.get("readable"))
    for r in rows:
        r["readable"] = bool(detect(r["careers_url"])[0])
    save_companies(rows, path)
    after = sum(1 for r in rows if r.get("readable"))
    print(f"rechecked {len(rows)} companies: readable {before} → {after}")


def summary(rows):
    by = {}
    for r in rows:
        k = by.setdefault(r["ats"], [0, 0])
        k[0] += 1
        k[1] += 1 if r.get("readable") else 0
    lines = [f"  {ats:<16} {n:>6} companies, {ok:>6} readable" for ats, (n, ok) in sorted(by.items(), key=lambda x: -x[1][0])]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--from", dest="src", metavar="DIR", help="local copy of the repository (read only)")
    ap.add_argument("--commit", help=f"commit to download / record (default {PINNED_COMMIT[:7]})")
    ap.add_argument("--recheck", action="store_true", help="only re-run detect() on companies.jsonl")
    ap.add_argument("--out", default=COMPANIES, help=argparse.SUPPRESS)
    a = ap.parse_args()

    if a.recheck:
        recheck(a.out)
        return
    commit = a.commit or PINNED_COMMIT
    if a.src:
        src = os.path.abspath(a.src)
        if not a.commit:
            commit = _local_commit(src) or commit
    else:
        print(f"Downloading the registry at commit {commit[:7]} …")
        src = download(commit)
    rows, stats = merge(load_companies(a.out), read_rows(src), _detect())
    save_companies(rows, a.out)
    write_attribution(commit, rows, os.path.join(os.path.dirname(a.out), "ATTRIBUTION.md"))
    readable = sum(1 for r in rows if r.get("readable"))
    print(f"source rows {stats['source_rows']} · retired left out {stats['retired']} · added {stats['added']} · "
          f"updated {stats['updated']} · kept from before {stats['kept_old']} · bad {stats['bad']}")
    print(f"companies.jsonl: {len(rows)} companies, {readable} readable, {len(rows) - readable} waiting for a reader")
    print(summary(rows))


def _read1(path):
    with open(path, encoding="utf-8") as f:
        return f.read().strip()


def _local_commit(src):
    """Commit of a local clone, read from its .git files (no git command run)."""
    root = src
    for _ in range(4):
        head = os.path.join(root, ".git", "HEAD")
        if os.path.exists(head):
            try:
                ref = _read1(head)
                if not ref.startswith("ref:"):
                    return ref
                ref = ref.split(None, 1)[1]
                p = os.path.join(root, ".git", ref)
                if os.path.exists(p):
                    return _read1(p)
                packed = os.path.join(root, ".git", "packed-refs")
                if os.path.exists(packed):
                    for line in _read1(packed).splitlines():
                        if line.strip().endswith(ref):
                            return line.split()[0]
            except OSError:
                return None
            return None
        root = os.path.dirname(root)
    return None


if __name__ == "__main__":
    main()
