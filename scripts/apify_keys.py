#!/usr/bin/env python3
"""
apify_keys.py — Apify API key pool with rate-limit failover and monthly reset state.

Reads keys from (in order, deduplicated):
  1. APIFY_TOKENS (comma, newline, or whitespace-separated tokens, or JSON list)
  2. APIFY_KEYS_FILE (JSON list or {"keys": [...]} or newline-separated file)
  3. APIFY_TOKEN (single fallback token)

Persists key status in a JSON dict (APIFY_STATE_FILE, default data/apify-key-state.json):
  - Never stores raw secret tokens (only sha256[:12] fingerprint + masked suffix).
  - Marks a key "exhausted" when Apify returns monthly usage/quota/credit limits (HTTP 402/403),
    recording exhausted_month (YYYY-MM) and reset_at (first day of next UTC month).
  - Automatically resets "exhausted" keys back to "active" once the calendar month rolls over.
  - Marks a key "rate_limited" with a short cooldown on HTTP 429 so the next key runs immediately.

CLI:
  python3 scripts/apify_keys.py status   # inspect the key pool dict and next reset dates
  python3 scripts/apify_keys.py reset    # manually mark all keys active again
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys
import time
import urllib.error

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_STATE_FILE = os.path.join(ROOT, "data", "apify-key-state.json")

RATE_COOLDOWN_SECS = 900  # 15 minutes for temporary 429 rate limits

EXHAUSTED_RE = re.compile(
    r"usage.?hard.?limit|monthly\s+usage|hard\s+limit\s+exceeded|"
    r"platform-feature-disabled|credit\s+balance|insufficient\s+(credit|balance|funds)|"
    r"plan\s+limit|quota\s+exceeded|exceeded\s+your\s+monthly|payment\s+required",
    re.I,
)
RATE_LIMIT_RE = re.compile(
    r"too\s+many\s+requests|rate.?limit|concurrent\s+runs\s+limit|actor-memory-limit",
    re.I,
)


def key_id(token):
    """Stable non-secret fingerprint for storing key state without leaking the token."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()[:12]


def mask_key(token):
    """Short masked display label like ...abcd."""
    t = (token or "").strip()
    if len(t) <= 6:
        return "***"
    return f"...{t[-4:]}"


def _parse_tokens_text(raw):
    raw = (raw or "").strip()
    if not raw:
        return []
    if raw.startswith("[") or raw.startswith("{"):
        try:
            data = json.loads(raw)
            if isinstance(data, dict):
                data = data.get("keys") or data.get("tokens") or []
            if isinstance(data, list):
                out = []
                for item in data:
                    if isinstance(item, str) and item.strip():
                        out.append(item.strip())
                    elif isinstance(item, dict) and str(item.get("token", "")).strip():
                        out.append(str(item["token"]).strip())
                return out
        except ValueError:
            pass
    return [p.strip() for p in re.split(r"[\s,;]+", raw) if p.strip()]


def load_tokens(env=None):
    """Return ordered, deduplicated list of Apify tokens from env / keys file."""
    env = env if env is not None else os.environ
    found = []
    found.extend(_parse_tokens_text(env.get("APIFY_TOKENS", "")))
    keys_file = (env.get("APIFY_KEYS_FILE") or "").strip()
    if keys_file and os.path.exists(keys_file):
        try:
            with open(keys_file, encoding="utf-8") as f:
                found.extend(_parse_tokens_text(f.read()))
        except OSError:
            pass
    single = (env.get("APIFY_TOKEN") or "").strip()
    if single:
        found.append(single)
    out, seen = [], set()
    for t in found:
        if t not in seen:
            seen.add(t)
            out.append(t)
    return out


def state_path(env=None):
    env = env if env is not None else os.environ
    p = (env.get("APIFY_STATE_FILE") or "").strip()
    return p or DEFAULT_STATE_FILE


def current_month(now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    return now.strftime("%Y-%m")


def next_month_reset_iso(now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    year = now.year + (1 if now.month == 12 else 0)
    month = 1 if now.month == 12 else now.month + 1
    return dt.datetime(year, month, 1, 0, 0, 0, tzinfo=dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_iso_ts(val):
    if not val:
        return None
    try:
        s = str(val).replace("Z", "+00:00")
        d = dt.datetime.fromisoformat(s)
        if d.tzinfo is None:
            d = d.replace(tzinfo=dt.timezone.utc)
        return d.timestamp()
    except ValueError:
        return None


def _reconcile_resets(state, now=None):
    """Reset any monthly-exhausted keys when the month changes, and expire temporary 429 cooldowns."""
    now_dt = now or dt.datetime.now(dt.timezone.utc)
    now_ts = now_dt.timestamp()
    cur_m = current_month(now_dt)
    changed = state.get("month") != cur_m
    state["month"] = cur_m
    keys = state.setdefault("keys", {})
    for info in keys.values():
        if not isinstance(info, dict):
            continue
        status = info.get("status", "active")
        if status == "exhausted":
            ex_m = info.get("exhausted_month")
            reset_ts = _parse_iso_ts(info.get("reset_at"))
            if (ex_m and ex_m != cur_m) or (reset_ts is not None and now_ts >= reset_ts):
                info["status"] = "active"
                info["exhausted_month"] = None
                info["reset_at"] = None
                info["cooldown_until"] = None
                info["reason"] = ""
                changed = True
        elif status == "rate_limited":
            cd_ts = _parse_iso_ts(info.get("cooldown_until"))
            if cd_ts is None or now_ts >= cd_ts:
                info["status"] = "active"
                info["cooldown_until"] = None
                info["reason"] = ""
                changed = True
    return changed


def load_state(path=None, env=None, now=None):
    p = path or state_path(env)
    try:
        with open(p, encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            data = {}
    except (OSError, ValueError):
        data = {}
    data.setdefault("month", current_month(now))
    data.setdefault("keys", {})
    if _reconcile_resets(data, now=now):
        save_state(data, p)
    return data


def save_state(state, path=None, env=None):
    p = path or state_path(env)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = f"{p}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, sort_keys=True)
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    os.replace(tmp, p)


def _ensure_key_entry(state, idx, token):
    kid = key_id(token)
    entry = state["keys"].get(kid)
    if not isinstance(entry, dict):
        entry = {
            "label": f"key_{idx + 1} ({mask_key(token)})",
            "status": "active",
            "reason": "",
            "exhausted_month": None,
            "reset_at": None,
            "cooldown_until": None,
            "last_used_at": None,
            "runs": 0,
            "failures": 0,
        }
        state["keys"][kid] = entry
    else:
        entry["label"] = f"key_{idx + 1} ({mask_key(token)})"
    return kid, entry


def classify_error(err):
    """Classify an Apify exception into ('exhausted'|'rate_limited'|'invalid'|'other', message)."""
    code = getattr(err, "code", None)
    body = ""
    if isinstance(err, urllib.error.HTTPError):
        try:
            body = err.read().decode("utf-8", errors="replace")
        except Exception:
            body = ""
    msg = f"HTTP {code}: {body}".strip() if code else str(err)
    msg_short = re.sub(r"\s+", " ", msg)[:240]
    if code == 401:
        return "invalid", msg_short
    if code == 402 or EXHAUSTED_RE.search(msg):
        return "exhausted", msg_short
    if code == 429 or RATE_LIMIT_RE.search(msg):
        return "rate_limited", msg_short
    if code == 403 and ("limit" in msg.lower() or "quota" in msg.lower() or "disabled" in msg.lower()):
        return "exhausted", msg_short
    return "other", msg_short


def mark_key_result(state, idx, token, outcome, reason="", now=None):
    """Update one key's dict entry ('ok', 'exhausted', 'rate_limited', 'invalid', 'other')."""
    now_dt = now or dt.datetime.now(dt.timezone.utc)
    _, entry = _ensure_key_entry(state, idx, token)
    entry["last_used_at"] = now_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    if outcome == "ok":
        entry["status"] = "active"
        entry["reason"] = ""
        entry["exhausted_month"] = None
        entry["reset_at"] = None
        entry["cooldown_until"] = None
        entry["runs"] = int(entry.get("runs", 0)) + 1
    elif outcome == "exhausted":
        entry["status"] = "exhausted"
        entry["reason"] = reason
        entry["exhausted_month"] = current_month(now_dt)
        entry["reset_at"] = next_month_reset_iso(now_dt)
        entry["cooldown_until"] = None
        entry["failures"] = int(entry.get("failures", 0)) + 1
    elif outcome == "rate_limited":
        entry["status"] = "rate_limited"
        entry["reason"] = reason
        cd = dt.datetime.fromtimestamp(now_dt.timestamp() + RATE_COOLDOWN_SECS, tz=dt.timezone.utc)
        entry["cooldown_until"] = cd.strftime("%Y-%m-%dT%H:%M:%SZ")
        entry["failures"] = int(entry.get("failures", 0)) + 1
    elif outcome == "invalid":
        entry["status"] = "invalid"
        entry["reason"] = reason
        entry["failures"] = int(entry.get("failures", 0)) + 1
    else:
        entry["failures"] = int(entry.get("failures", 0)) + 1
    return entry


def available_tokens(tokens=None, env=None, state_file=None, now=None):
    """Return [(idx, token, label)] for keys that are currently active (not exhausted/cooled down)."""
    env = env if env is not None else os.environ
    tokens = tokens if tokens is not None else load_tokens(env)
    p = state_file or state_path(env)
    state = load_state(p, env=env, now=now)
    out = []
    dirty = False
    for idx, tok in enumerate(tokens):
        kid = key_id(tok)
        existed = kid in state["keys"]
        _, entry = _ensure_key_entry(state, idx, tok)
        if not existed:
            dirty = True
        if entry.get("status", "active") == "active":
            out.append((idx, tok, entry["label"]))
    if dirty:
        save_state(state, p, env=env)
    return out, state, p


def call_with_rotation(fn, tokens=None, env=None, state_file=None, now=None, on_log=None):
    """Invoke fn(token) across active Apify keys, rotating immediately on quota/rate errors.

    Returns (result, key_label). Raises RuntimeError if no usable keys remain or all fail.
    """
    env = env if env is not None else os.environ
    tokens = tokens if tokens is not None else load_tokens(env)
    if not tokens:
        raise RuntimeError("No Apify keys configured (set APIFY_TOKENS or APIFY_TOKEN).")

    pool, state, p = available_tokens(tokens=tokens, env=env, state_file=state_file, now=now)
    if not pool:
        raise RuntimeError(
            "All Apify keys are currently exhausted or rate-limited "
            f"(state: {os.path.relpath(p, ROOT) if p.startswith(ROOT) else p})."
        )

    last_err = None
    for idx, tok, label in pool:
        try:
            res = fn(tok)
            mark_key_result(state, idx, tok, "ok", now=now)
            save_state(state, p, env=env)
            return res, label
        except (urllib.error.URLError, TimeoutError, ValueError, RuntimeError) as e:
            kind, msg = classify_error(e)
            last_err = e
            if kind in ("exhausted", "rate_limited", "invalid"):
                entry = mark_key_result(state, idx, tok, kind, reason=msg, now=now)
                save_state(state, p, env=env)
                if on_log:
                    extra = f" (resets {entry['reset_at']})" if entry.get("reset_at") else ""
                    on_log(f"  [apify_keys] {label} {kind}: {msg}{extra} — trying next key")
                continue
            mark_key_result(state, idx, tok, "other", reason=msg, now=now)
            save_state(state, p, env=env)
            raise

    raise RuntimeError(f"All active Apify keys failed: {last_err}")


def status_summary(env=None, state_file=None, now=None):
    env = env if env is not None else os.environ
    tokens = load_tokens(env)
    p = state_file or state_path(env)
    state = load_state(p, env=env, now=now)
    rows = []
    for idx, tok in enumerate(tokens):
        kid, entry = _ensure_key_entry(state, idx, tok)
        rows.append({"id": kid, **entry})
    save_state(state, p, env=env)
    return {"month": state["month"], "state_file": p, "keys": rows}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", nargs="?", default="status", choices=["status", "reset"])
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "reset":
        p = state_path()
        state = load_state(p)
        for info in state.get("keys", {}).values():
            if isinstance(info, dict):
                info["status"] = "active"
                info["exhausted_month"] = None
                info["reset_at"] = None
                info["cooldown_until"] = None
                info["reason"] = ""
        save_state(state, p)
        print(f"Reset all keys to active in {p}")
        return 0
    info = status_summary()
    if a.json:
        print(json.dumps(info, indent=2))
        return 0
    print(f"Apify key pool ({info['month']}) · {len(info['keys'])} key(s) · state: {info['state_file']}")
    if not info["keys"]:
        print("  No keys set (configure APIFY_TOKENS or APIFY_TOKEN).")
        return 0
    for k in info["keys"]:
        reset = f" · resets {k['reset_at']}" if k.get("reset_at") else ""
        cd = f" · cooldown until {k['cooldown_until']}" if k.get("cooldown_until") else ""
        why = f" · {k['reason']}" if k.get("reason") else ""
        print(f"  {k['label']:<20} {k['status']:<12} runs={k.get('runs', 0)}{reset}{cd}{why}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
