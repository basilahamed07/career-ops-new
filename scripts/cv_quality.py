#!/usr/bin/env python3
"""
cv_quality.py — automatic CV quality checks (what a resume checker would flag).

    check_quality(cv, style, my_years, pages) -> [{"rule", "level", "where", "message"}]

Rules: verbs, numbers, repetition, bold, pages, bullets, spelling. The checks only FLAG problems —
they never invent or fill in facts (a missing metric is a warning, never an auto-fix).
"""
import datetime as dt
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from cv_proofread import proofread
except ImportError:           # proofreader not installed: spelling rule is skipped
    proofread = None

DICT_PATH = "/usr/share/dict/american-english"

ACTION_VERBS = {v.lower() for v in """
Accelerated Achieved Adapted Administered Advised Analysed Analyzed Applied Architected Assembled Audited
Authored Automated Benchmarked Boosted Brought Built Calibrated Captured Championed Clarified Collaborated
Compiled Completed Configured Consolidated Containerised Containerized Contributed Converted Coordinated
Created Customised Customized Cut Debugged Decreased Defined Delivered Deployed Derived Designed Detected
Developed Devised Diagnosed Directed Documented Doubled Drove Eliminated Embedded Enabled Enforced Engineered
Enhanced Ensured Established Evaluated Exceeded Executed Expanded Extended Extracted Fine-tuned Fixed Formalised
Formalized Founded Generated Grew Guided Handled Hardened Identified Implemented Improved Increased Initiated
Instrumented Integrated Introduced Investigated Launched Led Leveraged Maintained Managed Mapped Mentored
Merged Migrated Mitigated Modelled Modeled Monitored Negotiated Onboarded Operated Optimised Optimized
Orchestrated Overhauled Owned Partnered Piloted Planned Prioritised Prioritized Produced Profiled Programmed
Prototyped Provisioned Published Raised Rebuilt Recommended Reduced Refactored Refined Released Remodelled
Replaced Researched Resolved Restructured Revamped Reviewed Rewrote Scaled Scoped Secured Shaped Shipped
Simplified Solved Sourced Spearheaded Standardised Standardized Streamlined Strengthened Supported Surfaced
Synthesised Synthesized Tested Tracked Trained Transformed Translated Tuned Unified Upgraded Validated
Wrote Won Ran Set Drafted Presented Taught Facilitated Curated Indexed Parallelised Parallelized Hosted
""".split()}

_dict_cache = None


def _dictionary():
    global _dict_cache
    if _dict_cache is None:
        try:
            with open(DICT_PATH, encoding="utf-8", errors="ignore") as f:
                _dict_cache = {w.strip() for w in f if w.strip()}
        except OSError:
            _dict_cache = set()
    return _dict_cache


def strip_bold(s):
    return (s or "").replace("**", "")


def first_word(bullet):
    m = re.match(r"[^A-Za-z]*([A-Za-z][A-Za-z\-']*)", strip_bold(bullet))
    return m.group(1) if m else ""


def is_action_verb(word):
    w = word.lower()
    if w in ACTION_VERBS:
        return True
    if w.endswith("ed") and len(w) > 3:
        d = _dictionary()
        return w in d and (w[:-2] in d or w[:-1] in d or (len(w) > 4 and w[:-3] in d))
    return False


# ── collection helpers ───────────────────────────────────────────────────
def _role_label(i, e):
    return f"experience[{i}] {e.get('title', '')} @ {e.get('company', '')}".strip()


def all_bullets(cv):
    """(where, bullet) for role bullets, group bullets and project bullets."""
    out = []
    for i, e in enumerate(cv.get("experience") or []):
        for b in e.get("bullets") or []:
            if b:
                out.append((_role_label(i, e), b))
        for j, g in enumerate(e.get("groups") or []):
            for b in g.get("bullets") or []:
                if b:
                    out.append((f"{_role_label(i, e)} / {g.get('name', f'group {j}')}", b))
    for i, p in enumerate(cv.get("projects") or []):
        for b in p.get("bullets") or []:
            if b:
                out.append((f"projects[{i}] {p.get('name', '')}".strip(), b))
    return out


def target_pages(style, my_years):
    rules = style.get("max_pages_by_years") or [{"max_years": 3, "pages": 1}]
    if my_years is not None:
        for r in rules:
            if my_years <= r.get("max_years", 0):
                return int(r["pages"])
    return int(style.get("max_pages", 2))


def _issue(rule, level, where, message):
    return {"rule": rule, "level": level, "where": where, "message": message}


def _short(b, n=60):
    b = strip_bold(b)
    return b if len(b) <= n else b[:n - 1].rstrip() + "…"


def _words(s):
    return re.findall(r"[a-z0-9]+(?:['\-][a-z0-9]+)*", strip_bold(s).lower())


def _end_date(end):
    if not end or str(end).lower() in ("present", "current", "now"):
        return dt.date.today()
    m = re.match(r"(\d{4})(?:-(\d{1,2}))?", str(end))
    return dt.date(int(m.group(1)), int(m.group(2) or 12), 1) if m else dt.date.today()


def _is_recent(e):
    return (dt.date.today() - _end_date(e.get("end"))).days <= 3 * 365


# ── rules ────────────────────────────────────────────────────────────────
def _verbs(bullets):
    out = []
    for where, b in bullets:
        plain = strip_bold(b).strip()
        fw = first_word(b)
        m = re.match(r"([^:]{2,90}?):\s", plain)
        if m:
            prefix = re.sub(r"\s*\([^)]*\)\s*$", "", m.group(1)).strip()
            if len(prefix.split()) >= 2 or not is_action_verb(fw):
                out.append(_issue("verbs", "error", where,
                                  f"Start with an action verb — move '{prefix}' into a project sub-heading (groups): "
                                  f"\"{_short(b)}\""))
                continue
        if not is_action_verb(fw):
            out.append(_issue("verbs", "error", where,
                              f"Bullet starts with '{fw or plain[:15]}', not an action verb: \"{_short(b)}\""))
    return out


def _numbers(bullets):
    return [_issue("numbers", "warn", where,
                   f"No number in: \"{_short(b)}\" — add a true metric (scale, %, time saved, users) if you have one")
            for where, b in bullets if not re.search(r"\d", b)]


def _repetition(cv, bullets):
    out = []
    verbs = {}
    for _, b in bullets:
        fw = first_word(b).lower()
        if fw:
            verbs.setdefault(fw, []).append(b)
    for v, bs in verbs.items():
        if len(bs) >= 3:
            out.append(_issue("repetition", "warn", "bullets",
                              f"'{v.capitalize()}' starts {len(bs)} bullets — vary the opening verbs"))
    # same 4+ word phrase in >=3 bullets
    grams = {}
    for idx, (_, b) in enumerate(bullets):
        w = _words(b)
        for n in range(4, 9):
            for k in range(len(w) - n + 1):
                grams.setdefault(tuple(w[k:k + n]), set()).add(idx)
    found = sorted((g for g, s in grams.items() if len(s) >= 3), key=lambda g: (-len(g), g))
    reported = []
    for g in found:
        phrase = " ".join(g)
        if any(phrase in r for r in reported):
            continue
        reported.append(phrase)
        out.append(_issue("repetition", "error", "bullets",
                          f"Phrase \"{phrase}\" repeats in {len(grams[g])} bullets — say it once (sub-heading/about line)"))
    # group / project names repeated inside bullets
    names = []
    for e in cv.get("experience") or []:
        names += [g.get("name") for g in e.get("groups") or []]
    names += [p.get("name") for p in cv.get("projects") or []]
    for name in {n for n in names if n and len(n) >= 3}:
        hits = [w for w, b in bullets if name.lower() in strip_bold(b).lower()]
        if hits:
            out.append(_issue("repetition", "error", hits[0],
                              f"Name '{name}' repeated inside {len(hits)} bullet(s) — it is already a heading"))
    return out


def _bold(cv, bullets, style):
    lo, hi = style.get("bold_ratio") or [0.03, 0.10]
    texts = [b for _, b in bullets] + ([cv["summary"]] if cv.get("summary") else [])
    total = sum(len(strip_bold(t)) for t in texts)
    if not total:
        return []
    bold = sum(len(m) for t in texts for m in re.findall(r"\*\*(.+?)\*\*", t))
    ratio = bold / total
    if ratio < lo:
        return [_issue("bold", "warn", "summary+bullets",
                       f"Only {ratio:.0%} of text is bold (aim {lo:.0%}–{hi:.0%}) — bold key tools and metrics with **…**")]
    if ratio > hi:
        return [_issue("bold", "warn", "summary+bullets",
                       f"{ratio:.0%} of text is bold (aim {lo:.0%}–{hi:.0%}) — bold only key tools and metrics")]
    return []


def _bullet_counts(cv, style):
    br = style.get("bullets_per_role") or {}
    out = []
    for i, e in enumerate(cv.get("experience") or []):
        n = len([b for b in e.get("bullets") or [] if b]) + sum(
            len([b for b in g.get("bullets") or [] if b]) for g in e.get("groups") or [])
        recent = _is_recent(e)
        lo, hi = br.get("recent" if recent else "older") or ([3, 6] if recent else [1, 3])
        if n < lo or n > hi:
            out.append(_issue("bullets", "warn", _role_label(i, e),
                              f"{n} bullets for a {'recent' if recent else 'older'} role (aim {lo}–{hi})"))
    pm = style.get("projects_max", 2)
    nproj = len(cv.get("projects") or [])
    if nproj > pm:
        out.append(_issue("bullets", "warn", "projects", f"{nproj} projects (max {pm}) — keep the strongest"))
    return out


def _allow_words(cv, master_text=""):
    parts = [cv.get("name", ""), cv.get("headline", "")]
    for g in cv.get("skills") or []:
        parts += [g.get("group", "")] + list(g.get("items") or [])
    for e in cv.get("experience") or []:
        parts += [e.get("company", ""), e.get("title", ""), e.get("location", "")]
        parts += [g.get("name", "") for g in e.get("groups") or []]
    parts += [p.get("name", "") for p in cv.get("projects") or []]
    parts += [x for p in cv.get("projects") or [] for x in p.get("tech") or []]
    parts.append(master_text or "")
    words = set()
    for w in re.findall(r"[A-Za-z][A-Za-z'\-]*", " ".join(str(p) for p in parts)):
        words.add(w)
        words.add(w.lower())
    return words


def _spelling(cv, bullets, style, master_text):
    if proofread is None:
        return []
    allow = _allow_words(cv, master_text)
    spelling = "American English" if "american" in str(style.get("spelling", "")).lower() else "British English"
    fields = [("headline", cv.get("headline", "")), ("summary", cv.get("summary", ""))]
    fields += [(w, b) for w, b in bullets]
    fields += [(f"experience[{i}] about", e.get("about", "")) for i, e in enumerate(cv.get("experience") or [])]
    out = []
    for where, text in fields:
        if not text:
            continue
        for it in proofread(strip_bold(text), spelling, allow):
            out.append(_issue("spelling", "error", where, f"{it.get('kind', 'spelling')}: '{it.get('text', '')}' — "
                                                          f"{it.get('message', '')}"))
    return out


def check_quality(cv, style, my_years, pages, master_text=""):
    bullets = all_bullets(cv)
    issues = []
    issues += _spelling(cv, bullets, style, master_text)
    issues += _verbs(bullets)
    issues += _numbers(bullets)
    issues += _repetition(cv, bullets)
    issues += _bold(cv, bullets, style)
    tp = target_pages(style, my_years)
    if pages is not None and pages > tp:
        yrs = f"{my_years:g} years" if my_years is not None else "your experience"
        issues.append(_issue("pages", "error", "document",
                             f"{pages} pages but the target is {tp} for {yrs} — cut older or weaker bullets"))
    issues += _bullet_counts(cv, style)
    return issues


def format_block(issues):
    """Text lines for the 'Quality:' block."""
    if not issues:
        return "Quality: all checks passed"
    errs = [i for i in issues if i["level"] == "error"]
    lines = [f"Quality: {len(errs)} error(s), {len(issues) - len(errs)} warning(s)"]
    for i in sorted(issues, key=lambda x: x["level"] != "error"):
        mark = "ERROR" if i["level"] == "error" else "warn "
        lines.append(f"  [{mark}] {i['rule']:<10} {i['where']}: {i['message']}")
    return "\n".join(lines)
