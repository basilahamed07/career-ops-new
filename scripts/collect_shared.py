#!/usr/bin/env python3
"""
collect_shared.py — collect jobs ONCE per country across all users, then distribute to each user's kit.

Reads all users from JOBFINDER_USERS (~/.config/job-finder-web/users.json), groups them by target
country, merges the union of their roles/keywords, runs scan_careers + scan_boards + run_apify
once per country (with same-day resume/checkpointing), and copies each country's run files into
every matching user's <kit_dir>/data/runs/ so each user's prescore + AI scoring stays segregated.
"""
import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import apify_keys as AK
import common as C


def _read_env_file(path):
    out = {}
    if not os.path.exists(path):
        return out
    try:
        with open(path, encoding="utf-8") as f:
            for raw in f:
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                if line.startswith("export "):
                    line = line[7:].strip()
                k, v = line.split("=", 1)
                k = k.strip()
                v = v.strip().strip('"').strip("'")
                if k:
                    out[k] = v
    except OSError:
        pass
    return out


def _read_profile_from(kit_dir):
    for rel in ("config/profile.yml", "config/profile.example.yml"):
        p = os.path.join(kit_dir, rel)
        if not os.path.exists(p):
            continue
        with open(p, encoding="utf-8") as f:
            lines = f.read().splitlines()

        def plist(key):
            items, inside = [], False
            for line in lines:
                if re.match(rf"^{re.escape(key)}:\s*(#.*)?$", line):
                    inside = True
                    continue
                if inside:
                    m = re.match(r'^\s+-\s+"?([^"#]+?)"?\s*(#.*)?$', line)
                    if m:
                        items.append(m.group(1).strip())
                        continue
                    if line.strip() and not line.startswith(" "):
                        break
            return items

        def pval(key, default=""):
            for line in lines:
                m = re.match(rf'^{re.escape(key)}:\s*"?([^"#\n]*?)"?\s*(#.*)?$', line)
                if m and m.group(1) != "":
                    return m.group(1).strip()
            return default

        return {
            "default_country": pval("default_country", "singapore").lower(),
            "sources": pval("sources", "full").lower(),
            "target_roles": plist("target_roles"),
            "title_keywords": plist("title_keywords"),
        }
    return {"default_country": "singapore", "sources": "full", "target_roles": [], "title_keywords": []}


def discover_kits(users_file=None, fallback_root=ROOT):
    path = users_file or os.environ.get("JOBFINDER_USERS") or os.path.expanduser("~/.config/job-finder-web/users.json")
    kits = []
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            seen = set()
            for u in (data.get("users") or {}).values():
                k = u.get("kit_dir")
                if k and os.path.isdir(k):
                    rk = os.path.realpath(k)
                    if rk not in seen:
                        seen.add(rk)
                        kits.append(os.path.abspath(k))
        except (OSError, ValueError):
            pass
    return kits or [os.path.abspath(fallback_root)]


def _dedupe(seq):
    out, seen = [], set()
    for item in seq:
        s = (item or "").strip()
        low = s.lower()
        if s and low not in seen:
            seen.add(low)
            out.append(s)
    return out


def build_country_plan(kits):
    """Group kits by country and merge the union of roles/keywords per country (+ global union)."""
    by_country = {}
    all_roles, all_keywords = [], []
    kit_configs = {}
    for kit in kits:
        env = _read_env_file(os.path.join(kit, ".env"))
        prof = _read_profile_from(kit)
        raw_c = env.get("JOB_COUNTRIES") or prof["default_country"] or "singapore"
        countries = [c.strip().lower() for c in raw_c.split() if c.strip()]
        kit_configs[kit] = {"env": env, "profile": prof, "countries": countries}
        all_roles.extend(prof["target_roles"])
        all_keywords.extend(prof["title_keywords"])

        skip_apify = bool(env.get("SKIP_APIFY")) or (prof["sources"] == "free")
        skip_registry = bool(env.get("SKIP_REGISTRY"))
        for c in countries:
            slot = by_country.setdefault(c, {
                "kits": [],
                "roles": [],
                "keywords": [],
                "want_apify": False,
                "want_registry": False,
            })
            if kit not in slot["kits"]:
                slot["kits"].append(kit)
            slot["roles"].extend(prof["target_roles"])
            slot["keywords"].extend(prof["title_keywords"])
            if not skip_apify:
                slot["want_apify"] = True
            if not skip_registry:
                slot["want_registry"] = True

    for c, slot in by_country.items():
        slot["roles"] = _dedupe(slot["roles"])
        slot["keywords"] = _dedupe(slot["keywords"])
    return by_country, _dedupe(all_roles), _dedupe(all_keywords), kit_configs


def _nonempty(path):
    try:
        return os.path.exists(path) and os.path.getsize(path) > 0
    except OSError:
        return False


def distribute_country_files(day, country, shared_dir, kits):
    """Copy today's collected country JSONs into each matching user's <kit_dir>/data/runs/."""
    names = (
        f"{day}-careers-{country}.json",
        f"{day}-boards-{country}.json",
        f"{day}-{country}.json",
    )
    copied = 0
    for kit in kits:
        dst_dir = os.path.join(kit, "data", "runs")
        os.makedirs(dst_dir, exist_ok=True)
        for name in names:
            src = os.path.join(shared_dir, name)
            if _nonempty(src):
                dst = os.path.join(dst_dir, name)
                if os.path.abspath(src) != os.path.abspath(dst):
                    shutil.copy2(src, dst)
                copied += 1
    return copied


def _merged_apify_env(base_env, kit_configs):
    """Collect Apify token env vars from process env or configured kits without printing secrets."""
    env = dict(base_env)
    if AK.load_tokens(env):
        return env
    tokens = []
    for cfg in kit_configs.values():
        ke = cfg["env"]
        tokens.extend(AK.load_tokens(ke))
        if not env.get("APIFY_STATE_FILE") and ke.get("APIFY_STATE_FILE"):
            env["APIFY_STATE_FILE"] = ke["APIFY_STATE_FILE"]
    if tokens:
        seen, uniq = set(), []
        for t in tokens:
            if t not in seen:
                seen.add(t)
                uniq.append(t)
        env["APIFY_TOKENS"] = ",".join(uniq)
    return env


DEFAULT_RETENTION_DAYS = 7
DEFAULT_LOG_RETENTION_DAYS = 30
_DAY_DIR_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _env_days(name, default):
    raw = os.environ.get(name, "")
    if not str(raw).strip():
        return default
    try:
        return max(0, int(str(raw).strip()))
    except ValueError:
        return default


def _prune_entries_older_than(directory, cutoff, include_dirs=False, keep_hidden=True, name_prefix=None):
    """Remove matching entries in `directory` whose mtime is strictly older than `cutoff`."""
    if not os.path.isdir(directory):
        return 0
    removed = 0
    for entry in os.listdir(directory):
        if keep_hidden and entry.startswith("."):
            continue
        if name_prefix and not entry.startswith(name_prefix):
            continue
        path = os.path.join(directory, entry)
        try:
            mtime = os.path.getmtime(path)
        except OSError:
            continue
        if mtime >= cutoff:
            continue
        try:
            if os.path.isdir(path) and not os.path.islink(path):
                if include_dirs:
                    shutil.rmtree(path, ignore_errors=True)
                    removed += 1
            else:
                os.unlink(path)
                removed += 1
        except OSError:
            pass
    return removed


def prune_shared_runs(shared_root=None, days=None, now=None, keep_day=None):
    """Delete data/shared-runs/<day> folders and stale files older than `days` (default 7)."""
    shared_root = shared_root or os.environ.get("SHARED_RUNS_DIR") or os.path.join(ROOT, "data", "shared-runs")
    days = _env_days("RUN_RETENTION_DAYS", DEFAULT_RETENTION_DAYS) if days is None else max(0, int(days))
    if days <= 0 or not os.path.isdir(shared_root):
        return 0
    now_ts = time.time() if now is None else float(now)
    cutoff = now_ts - days * 86400
    today_date = dt.datetime.fromtimestamp(now_ts, dt.timezone.utc).date()
    removed = 0
    for entry in os.listdir(shared_root):
        if entry.startswith(".") or (keep_day and entry == keep_day):
            continue
        path = os.path.join(shared_root, entry)
        try:
            mtime = os.path.getmtime(path)
        except OSError:
            continue
        expired = mtime < cutoff
        if _DAY_DIR_RE.match(entry):
            try:
                folder_date = dt.date.fromisoformat(entry)
                if (today_date - folder_date).days > days:
                    expired = True
            except ValueError:
                pass
        if not expired:
            continue
        try:
            if os.path.isdir(path) and not os.path.islink(path):
                shutil.rmtree(path, ignore_errors=True)
            else:
                os.unlink(path)
            removed += 1
        except OSError:
            pass
    return removed


def prune_kit_runs(kit_dir, days=None, log_days=None, now=None):
    """Delete per-kit scan files (data/runs, data/shortlist, temp prompts) older than `days` (default 7)."""
    if not kit_dir or not os.path.isdir(kit_dir):
        return 0
    days = _env_days("RUN_RETENTION_DAYS", DEFAULT_RETENTION_DAYS) if days is None else max(0, int(days))
    log_days = _env_days("LOG_RETENTION_DAYS", DEFAULT_LOG_RETENTION_DAYS) if log_days is None else max(0, int(log_days))
    now_ts = time.time() if now is None else float(now)
    removed = 0
    if days > 0:
        cutoff = now_ts - days * 86400
        removed += _prune_entries_older_than(os.path.join(kit_dir, "data", "runs"), cutoff, keep_hidden=True)
        removed += _prune_entries_older_than(os.path.join(kit_dir, "data", "shortlist"), cutoff, keep_hidden=True)
        removed += _prune_entries_older_than(
            os.path.join(kit_dir, "data"), cutoff, keep_hidden=False, name_prefix=".resume-prompt-"
        )
        removed += _prune_entries_older_than(
            os.path.join(kit_dir, "logs"), cutoff, include_dirs=True, keep_hidden=False, name_prefix=".parallel-"
        )
    if log_days > 0:
        log_cutoff = now_ts - log_days * 86400
        logs_dir = os.path.join(kit_dir, "logs")
        if os.path.isdir(logs_dir):
            for entry in os.listdir(logs_dir):
                if not entry.endswith(".log"):
                    continue
                p = os.path.join(logs_dir, entry)
                try:
                    if os.path.isfile(p) and os.path.getmtime(p) < log_cutoff:
                        os.unlink(p)
                        removed += 1
                except OSError:
                    pass
    return removed


def prune_all(shared_root=None, users_file=None, days=None, log_days=None, now=None, fallback_root=ROOT):
    """Prune expired shared-runs plus every configured user kit's runs/shortlist/logs."""
    total = prune_shared_runs(shared_root=shared_root, days=days, now=now)
    kits = discover_kits(users_file=users_file, fallback_root=fallback_root)
    root_real = os.path.realpath(fallback_root)
    if all(os.path.realpath(k) != root_real for k in kits):
        kits.append(os.path.abspath(fallback_root))
    for kit in kits:
        total += prune_kit_runs(kit, days=days, log_days=log_days, now=now)
    return total


def collect_all(day=None, shared_root=None, users_file=None, resume=True, run_cmd=None, skip_apify=False,
                retention_days=None):
    day = day or os.environ.get("RUN_DATE") or dt.datetime.utcnow().date().isoformat()
    shared_root = shared_root or os.environ.get("SHARED_RUNS_DIR") or os.path.join(ROOT, "data", "shared-runs")
    prune_shared_runs(shared_root=shared_root, days=retention_days, keep_day=day)
    day_dir = os.path.join(shared_root, day)
    os.makedirs(day_dir, exist_ok=True)

    kits = discover_kits(users_file=users_file)
    plan, global_roles, global_keywords, kit_configs = build_country_plan(kits)
    if not plan:
        print("collect_shared: no countries configured.")
        return 0

    global_roles_file = os.path.join(day_dir, "global-roles.json")
    with open(global_roles_file, "w", encoding="utf-8") as f:
        json.dump({"roles": global_roles, "keywords": global_keywords}, f, ensure_ascii=False, indent=1)

    base_env = dict(os.environ)
    base_env["RUN_DATE"] = day
    base_env["RUNS_DIR"] = day_dir
    base_env["SHARED_UNKNOWN_CACHE"] = os.path.join(day_dir, f"{day}-unknown-raw.json")
    if not base_env.get("APIFY_STATE_FILE"):
        base_env["APIFY_STATE_FILE"] = os.path.join(ROOT, "data", "apify-key-state.json")
    base_env = _merged_apify_env(base_env, kit_configs)

    runner = run_cmd or (lambda cmd, env: subprocess.run(cmd, cwd=ROOT, env=env).returncode)
    py = sys.executable
    failures = 0

    print(f"== Shared collection {day} · {len(kits)} user kit(s) · {len(plan)} country(ies): {', '.join(sorted(plan))}")
    for country in sorted(plan):
        slot = plan[country]
        roles_file = os.path.join(day_dir, f"{country}-roles.json")
        done_file = os.path.join(day_dir, f"{country}-roles.done.json")
        prev_roles, prev_kws = set(), set()
        if os.path.exists(done_file):
            try:
                with open(done_file, encoding="utf-8") as df:
                    prev = json.load(df)
                prev_roles = {r.lower() for r in prev.get("roles", [])}
                prev_kws = {k.lower() for k in prev.get("keywords", [])}
            except (OSError, ValueError):
                pass
        same_or_subset = (
            bool(prev_roles or prev_kws)
            and {r.lower() for r in slot["roles"]} <= prev_roles
            and {k.lower() for k in slot["keywords"]} <= prev_kws
        )
        can_resume = resume and same_or_subset
        with open(roles_file, "w", encoding="utf-8") as f:
            json.dump({"roles": slot["roles"], "keywords": slot["keywords"]}, f, ensure_ascii=False, indent=1)

        print(f"──── shared:{country} ({len(slot['kits'])} user(s), {len(slot['roles'])} role(s), {len(slot['keywords'])} keyword(s)) ────")

        careers_out = os.path.join(day_dir, f"{day}-careers-{country}.json")
        careers_ok = True
        if can_resume and _nonempty(careers_out):
            print(f"── shared careers:{country} skipped (already collected for {day})")
        else:
            cmd = [py, os.path.join(ROOT, "scripts", "scan_careers.py"),
                   "--country", country, "--roles-file", roles_file,
                   "--unknown-roles-file", global_roles_file, "--out-dir", day_dir]
            if slot["want_registry"] and not os.environ.get("SKIP_REGISTRY"):
                cmd.append("--registry")
            rc = runner(cmd, base_env)
            if rc != 0:
                print(f"   shared careers:{country} FAILED (code {rc})")
                failures += 1
                careers_ok = False

        boards_out = os.path.join(day_dir, f"{day}-boards-{country}.json")
        boards_ok = True
        if can_resume and _nonempty(boards_out):
            print(f"── shared boards:{country} skipped (already collected for {day})")
        else:
            cmd = [py, os.path.join(ROOT, "scripts", "scan_boards.py"),
                   "--country", country, "--roles-file", roles_file, "--out-dir", day_dir]
            rc = runner(cmd, base_env)
            if rc != 0:
                print(f"   shared boards:{country} FAILED (code {rc})")
                failures += 1
                boards_ok = False

        apify_out = os.path.join(day_dir, f"{day}-{country}.json")
        has_tokens = bool(AK.load_tokens(base_env))
        if skip_apify or os.environ.get("SKIP_APIFY") or not slot["want_apify"] or not has_tokens:
            print(f"── shared apify:{country} skipped (free mode or no Apify keys)")
        elif can_resume and _nonempty(apify_out):
            print(f"── shared apify:{country} skipped (already collected for {day})")
        elif slot["roles"]:
            kw_file = os.path.join(day_dir, f"{country}-apify-keywords.txt")
            with open(kw_file, "w", encoding="utf-8") as f:
                f.write("\n".join(slot["roles"]) + "\n")
            cmd = [py, os.path.join(ROOT, "scripts", "run_apify.py"),
                   "--country", country, "--keywords-file", kw_file, "--out-dir", day_dir]
            rc = runner(cmd, base_env)
            if rc != 0:
                print(f"   shared apify:{country} FAILED (code {rc})")
                failures += 1

        if careers_ok and boards_ok:
            with open(done_file, "w", encoding="utf-8") as f:
                json.dump({"roles": slot["roles"], "keywords": slot["keywords"]}, f, ensure_ascii=False, indent=1)

        copied = distribute_country_files(day, country, day_dir, slot["kits"])
        print(f"── distributed {copied} file(s) for {country} → {len(slot['kits'])} user kit(s)")

    return 1 if failures else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--date", help="run date YYYY-MM-DD (default: RUN_DATE or UTC today)")
    ap.add_argument("--shared-dir", help="shared runs directory (default: data/shared-runs)")
    ap.add_argument("--users-file", help="path to users.json")
    ap.add_argument("--force", action="store_true", help="re-collect even if today's files exist")
    ap.add_argument("--skip-apify", action="store_true")
    ap.add_argument("--prune", action="store_true", help="delete shared-runs and per-kit scan files older than retention days")
    ap.add_argument("--prune-kit", metavar="KIT_DIR", help="delete scan files older than retention days in one kit only")
    ap.add_argument("--retention-days", type=int, default=None, help="days to keep scan outputs (default: RUN_RETENTION_DAYS or 7)")
    ap.add_argument("--log-days", type=int, default=None, help="days to keep logs/*.log (default: LOG_RETENTION_DAYS or 30)")
    a = ap.parse_args(argv)
    if a.prune_kit:
        n = prune_kit_runs(a.prune_kit, days=a.retention_days, log_days=a.log_days)
        print(f"prune_kit_runs: removed {n} expired item(s) from {a.prune_kit}")
        return 0
    if a.prune:
        n = prune_all(shared_root=a.shared_dir, users_file=a.users_file, days=a.retention_days, log_days=a.log_days)
        print(f"prune_all: removed {n} expired item(s)")
        return 0
    return collect_all(
        day=a.date,
        shared_root=a.shared_dir,
        users_file=a.users_file,
        resume=not a.force,
        skip_apify=a.skip_apify,
        retention_days=a.retention_days,
    )


if __name__ == "__main__":
    sys.exit(main())
