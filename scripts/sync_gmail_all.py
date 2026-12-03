#!/usr/bin/env python3
"""
sync_gmail_all.py — run read-only Gmail scan for every configured user kit and rebuild their site.

Triggered every 3 hours (8x/day) by kit-gmail.timer so applied statuses, interviews,
offers, and rejections appear automatically on the dashboard.
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
USERS_PATH = os.environ.get("JOBFINDER_USERS") or os.path.expanduser("~/.config/job-finder-web/users.json")


def _env_site_dir(kit_dir):
    env_p = os.path.join(kit_dir, ".env")
    try:
        with open(env_p, encoding="utf-8") as f:
            for line in f:
                s = line.strip()
                if s.startswith("SITE_DIR="):
                    val = s.split("=", 1)[1].strip().strip('"').strip("'")
                    if val:
                        return val
    except OSError:
        pass
    return os.path.join(kit_dir, "site")


def discover_kits(users_path=USERS_PATH, root=ROOT):
    """Return deduplicated [(kit_dir, site_dir), ...] to check."""
    out, seen = [], set()

    def add(kit_dir, site_dir):
        if not kit_dir or not os.path.isdir(kit_dir):
            return
        real = os.path.realpath(kit_dir)
        if real in seen:
            return
        seen.add(real)
        out.append((kit_dir, site_dir or _env_site_dir(kit_dir)))

    add(root, _env_site_dir(root))
    try:
        with open(users_path, encoding="utf-8") as f:
            users = (json.load(f) or {}).get("users") or {}
        for u in users.values():
            if isinstance(u, dict):
                add(u.get("kit_dir"), u.get("site_dir"))
    except (OSError, ValueError):
        pass
    return out


def has_gmail(kit_dir):
    g = os.path.join(kit_dir, "data", "google")
    return os.path.exists(os.path.join(g, "imap.json")) or os.path.exists(os.path.join(g, "token.json"))


def sync_one(kit_dir, site_dir, days=14):
    if not has_gmail(kit_dir):
        return True, "skipped (not connected)"
    gmail_py = os.path.join(kit_dir, "scripts", "gmail_status.py")
    if not os.path.isfile(gmail_py):
        gmail_py = os.path.join(ROOT, "scripts", "gmail_status.py")
    p = subprocess.run([sys.executable, gmail_py, "scan", "--days", str(int(days))],
                       cwd=kit_dir, capture_output=True, text=True, timeout=90)
    if p.returncode != 0:
        return False, (p.stderr or p.stdout or "scan failed").strip()
    build_py = os.path.join(kit_dir, "scripts", "build_site.py")
    if not os.path.isfile(build_py):
        build_py = os.path.join(ROOT, "scripts", "build_site.py")
    b = subprocess.run([sys.executable, build_py, "--out", site_dir],
                       cwd=kit_dir, capture_output=True, text=True, timeout=60)
    if b.returncode != 0:
        return False, (b.stderr or b.stdout or "site build failed").strip()
    return True, (p.stdout or "ok").strip()


def main():
    days = int(os.environ.get("GMAIL_SYNC_DAYS") or 14)
    kits = discover_kits()
    failed = 0
    for kit_dir, site_dir in kits:
        ok, msg = sync_one(kit_dir, site_dir, days=days)
        print(f"[{os.path.basename(kit_dir)}] {msg}")
        if not ok:
            failed += 1
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
