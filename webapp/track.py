"""'Applied' / 'Not interested' buttons: update one user's tracker, refresh applied.json, rebuild their site.

Only files inside the user's own kit folder are written. Never touches .env.
"""
import logging
import os
import subprocess
import sys
import threading
from urllib.parse import urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import build_site as B  # noqa: E402
import tracker as T  # noqa: E402

ALLOWED = ("applied", "skipped", "new", "shortlisted", "evaluated", "ready", "untrack")   # the last five = Undo
UNDO_ONLY = ("new", "shortlisted", "evaluated", "ready", "untrack")
log = logging.getLogger("jobfinder.track")


class BadInput(ValueError):
    pass


def validate(data):
    """Return (url, status, job-fields) or raise BadInput. job["_restore"] = status to put other rows of the
    same job back to when status == "untrack"."""
    if not isinstance(data, dict):
        raise BadInput("Bad request.")
    url, status = data.get("url"), data.get("status")
    p = urlparse(url) if isinstance(url, str) else None
    if not p or p.scheme not in ("http", "https") or not p.netloc or len(url) > 2000:
        raise BadInput("That job link is not valid.")
    if status not in ALLOWED:
        raise BadInput("That status is not allowed.")
    job = {k: data.get(k) for k in ("title", "company", "country", "score")
           if isinstance(data.get(k), (str, int, float)) and not isinstance(data.get(k), bool)}
    restore = data.get("restore")
    if restore is not None:
        if status != "untrack" or restore not in T.STATUSES:
            raise BadInput("That status is not allowed.")
        job["_restore"] = restore
    return url.strip(), status, job


def from_admin_view(data, referer=""):
    """True when the click came from a page under /as/<name>/ (an admin looking at someone else's site).
    Based on the page path the JS sends and the Referer header. A hand-made API call that sends neither
    is not detected, but it only ever writes to the caller's OWN tracker, never the viewed user's."""
    paths = []
    if isinstance(data, dict) and isinstance(data.get("page"), str):
        paths.append(data["page"])
    if referer:
        paths.append(urlparse(referer).path)
    return any(p.startswith("/as/") for p in paths)


def kit_root(kit_dir):
    """The kit folder if it is a real directory whose data/ folder stays inside it, else None."""
    if not kit_dir or not os.path.isdir(kit_dir):
        return None
    root = os.path.realpath(kit_dir)
    data = os.path.join(root, "data")
    if os.path.lexists(data) and os.path.realpath(data) != data:
        return None
    return root


def apply_track(kit_dir, site_dir, url, status, job):
    """Write the new status to the kit's tracker and refresh site/applied.json. Returns the tracker row."""
    root = kit_root(kit_dir)
    if not root:
        raise BadInput("Your account has no kit folder.")
    if status == "untrack":
        removed = T.untrack(url, job.get("_restore"), root=root)
        row = {"status": "untracked", "previous": None, "created": False, "removed": removed}
    else:
        row = T.track(url, status, job, root=root)
    try:   # the tracker is already saved; a failed applied.json refresh must not look like a failed click
        if site_dir and os.path.isdir(site_dir):
            rows = T.load(os.path.join(root, "data", "tracker.md"))
            B.write_applied_json(site_dir, {T.norm_url(r["url"]): r["status"] for r in rows if r["url"]})
    except OSError as e:
        log.warning("applied.json refresh failed: %s", e)
    return row


def _build(kit_dir, site_dir):
    script = os.path.join(kit_dir, "scripts", "build_site.py")
    if not os.path.isfile(script):
        return
    subprocess.run([sys.executable, "scripts/build_site.py", "--out", site_dir], cwd=kit_dir, timeout=180,
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class SiteRebuilder:
    """Rebuild a user's site in a background thread. Never two builds of the same site at once:
    requests that arrive during a build are merged into one more build afterwards."""

    def __init__(self, runner=None):
        self.runner = runner or _build
        self._lock = threading.Lock()
        self._state = {}

    def request(self, kit_dir, site_dir):
        key = (kit_dir, site_dir)
        with self._lock:
            st = self._state.setdefault(key, {"running": False, "dirty": False})
            if st["running"]:
                st["dirty"] = True
                return
            st["running"] = True
        threading.Thread(target=self._loop, args=(key,), daemon=True).start()

    def _loop(self, key):
        while True:
            try:
                self.runner(*key)
            except Exception:  # a failed build must never crash the web app; the old pages stay
                pass
            with self._lock:
                st = self._state[key]
                if st["dirty"]:
                    st["dirty"] = False
                    continue
                st["running"] = False
                return

    def idle(self):
        with self._lock:
            return not any(s["running"] for s in self._state.values())
