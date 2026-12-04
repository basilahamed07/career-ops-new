"""
common.py — shared helpers for the JOB FINDER scripts (standard library only).

Every script in scripts/ imports from here, so the kit reads profile, country
and provider files the same way everywhere.
"""
import datetime as dt
import json
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = "Mozilla/5.0 (JobFinderKit; personal job search; +https://github.com/)"


# ── kit files ────────────────────────────────────────────────────────────
def path(*parts):
    return os.path.join(ROOT, *parts)


def read_text(rel):
    with open(path(rel), encoding="utf-8") as f:
        return f.read()


def json_block(file_path):
    """Return the first ```json block of a Markdown file as a dict."""
    with open(file_path, encoding="utf-8") as f:
        text = f.read()
    m = re.search(r"```json\s*(\{.*?\})\s*```", text, re.S)
    if not m:
        sys.exit(f"No ```json block found in {file_path}")
    return json.loads(m.group(1))


def country_cfg(country):
    p = path("countries", f"{country}.md")
    if not os.path.exists(p):
        have = sorted(f[:-3] for f in os.listdir(path("countries")) if not f.startswith("_"))
        sys.exit(f"Unknown country '{country}'. Available: {', '.join(have)}")
    return json_block(p)


# ── tiny profile.yml reader (no PyYAML needed) ──────────────────────────
def _profile_lines():
    # a fresh clone has only the example (config/profile.yml is private and git-ignored)
    name = "config/profile.yml" if os.path.exists(path("config", "profile.yml")) else "config/profile.example.yml"
    return read_text(name).splitlines()


def profile_list(key, limit=None):
    """Read a top-level YAML list like:  key:\n  - "a"\n  - b"""
    out, inside = [], False
    for line in _profile_lines():
        if re.match(rf"^{re.escape(key)}:\s*(#.*)?$", line):
            inside = True
            continue
        if inside:
            m = re.match(r'^\s+-\s+"?([^"#]+?)"?\s*(#.*)?$', line)
            if m:
                out.append(m.group(1).strip())
                continue
            if line.strip() and not line.startswith(" "):
                break
    return out[:limit] if limit else out


def profile_value(dotted, default=None):
    """Read a scalar like 'cost_cap_usd_per_run' or 'sponsorship.mode' (2 levels max)."""
    parts = dotted.split(".")
    lines = _profile_lines()
    if len(parts) == 1:
        for line in lines:
            m = re.match(rf'^{re.escape(parts[0])}:\s*"?([^"#\n]*?)"?\s*(#.*)?$', line)
            if m and m.group(1) != "":
                return m.group(1)
        return default
    inside = False
    for line in lines:
        if re.match(rf"^{re.escape(parts[0])}:\s*(#.*)?$", line):
            inside = True
            continue
        if inside:
            if line.strip() and not line.startswith(" "):
                break
            m = re.match(rf'^\s+{re.escape(parts[1])}:\s*"?([^"#\n]*?)"?\s*(#.*)?$', line)
            if m:
                return m.group(1)
    return default


def target_roles():
    return profile_list("target_roles", 4)


def title_keywords():
    return profile_list("title_keywords")


# ── tracker ──────────────────────────────────────────────────────────────
def tracker_urls():
    p = path("data", "tracker.md")
    if not os.path.exists(p):
        return set()
    with open(p, encoding="utf-8") as f:
        return set(re.findall(r"https?://[^\s|)]+", f.read()))


# ── run window ───────────────────────────────────────────────────────────
def window_days(cfg, today=None):
    """How many days back to look. config/profile.yml → search_window_days (global, all countries) wins;
    otherwise the country's weekday / Monday window."""
    g = profile_value("search_window_days")
    if g not in (None, ""):
        try:
            return max(1, int(g))
        except (TypeError, ValueError):
            pass
    today = today or dt.date.today()
    if today.weekday() == 0:
        return int(cfg.get("monday_window_days", 3))
    return int(cfg.get("weekday_window_days", 1))


# ── matching ─────────────────────────────────────────────────────────────
def _word_re(term):
    # word-aware so "AI" matches "AI Engineer" but not "Maintenance"
    return re.compile(rf"(?<![A-Za-z0-9]){re.escape(term)}(?![A-Za-z0-9])", re.I)


def title_matches(title, roles=None, keywords=None):
    roles = roles if roles is not None else target_roles()
    keywords = keywords if keywords is not None else title_keywords()
    t = title or ""
    return any(_word_re(x).search(t) for x in list(roles) + list(keywords))


def location_matches(location, words, allow_remote=True):
    loc = location or ""
    if not words:
        return True
    if allow_remote and re.search(r"\bremote\b|\banywhere\b", loc, re.I):
        return True
    return any(_word_re(w).search(loc) for w in words)


# ── text + dates ─────────────────────────────────────────────────────────
def clean_text(v, limit=None):
    if v is None:
        return ""
    s = str(v)
    s = (s.replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"')
           .replace("&#39;", "'").replace("&nbsp;", " ").replace("&amp;", "&"))
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s[:limit] if limit else s


def parse_date(v):
    """Return a date from ISO strings, epoch ms/s, RFC-822, or Workday 'Posted N Days Ago'."""
    if v in (None, ""):
        return None
    if isinstance(v, (int, float)):
        secs = v / 1000 if v > 10**11 else v
        return dt.datetime.utcfromtimestamp(secs).date()
    s = str(v).strip()
    m = re.match(r"Posted\s+(Today|Yesterday|(\d+)\+?\s+Days?\s+Ago)", s, re.I)
    if m:
        if m.group(1).lower() == "today":
            return dt.date.today()
        if m.group(1).lower() == "yesterday":
            return dt.date.today() - dt.timedelta(days=1)
        if "+" in s:
            return None  # "30+ Days Ago" is unbounded
        return dt.date.today() - dt.timedelta(days=int(m.group(2)))
    try:
        return dt.date.fromisoformat(s[:10])
    except ValueError:
        pass
    from email.utils import parsedate_to_datetime
    try:
        return parsedate_to_datetime(s).date()
    except (TypeError, ValueError):
        return None


# ── HTTP ─────────────────────────────────────────────────────────────────
def http(url, data=None, headers=None, timeout=30):
    """GET (or POST when data is given). Returns body text. Raises on HTTP errors."""
    h = {"User-Agent": UA, "Accept": "application/json, text/xml, */*"}
    if headers:
        h.update(headers)
    body = None
    if data is not None:
        body = json.dumps(data).encode()
        h.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=body, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace")


def run_date():
    """The daily run's date. run_daily.sh sets RUN_DATE once, so a run that crosses midnight keeps one date."""
    v = os.environ.get("RUN_DATE", "")
    try:
        return dt.date.fromisoformat(v) if v else dt.date.today()
    except ValueError:
        return dt.date.today()


def runs_dir():
    return os.environ.get("RUNS_DIR") or path("data", "runs")


def save_run(name, meta, jobs):
    out_dir = runs_dir()
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, name)
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "jobs": jobs}, f, ensure_ascii=False, indent=1)
    return os.path.relpath(out, ROOT)
