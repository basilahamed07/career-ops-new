"""filenames.py — names for the files the user downloads: Priya_Sharma_CV_ByteDance.pdf (standard library only).

download_name(person, company, kind, role=None, ext="pdf")  ->  safe file name
content_disposition(filename, attachment=True)               ->  Content-Disposition header value
person_name(cv=None, kit_dir=None)                           ->  candidate name (cv.json, then profile.yml, then "CV")
"""
import json
import os
import re
import unicodedata
from urllib.parse import quote

MAX_LEN = 80
KINDS = {"cv": "CV", "cover": "Cover_Letter", "cover_letter": "Cover_Letter"}
_SUFFIX = re.compile(
    r"[\s,]+(?:pte\.?\s*ltd\.?|pvt\.?\s*ltd\.?|private\s+limited|co\.?\s*ltd\.?|ltd\.?|limited|inc\.?|incorporated|"
    r"corp\.?|corporation|llc|llp|l\.l\.c\.?|gmbh|ag|plc|pvt\.?|s\.?a\.?|b\.?v\.?|ug|kg|co\.?)$", re.I)


def clean(text):
    """Letters and digits (any language) kept; spaces/punctuation become one '_'."""
    t = unicodedata.normalize("NFC", str(text or ""))
    t = "".join(ch if ch.isalnum() else "_" for ch in t)
    return re.sub(r"_+", "_", t).strip("_")


def strip_company_suffix(company):
    c = str(company or "").strip()
    for _ in range(3):
        n = _SUFFIX.sub("", c).strip(" ,.")
        if n == c or not n:
            break
        c = n
    return c


def download_name(person, company, kind="cv", role=None, ext="pdf", tag=None):
    """e.g. Priya_Sharma_CV_ByteDance.pdf; add `role` only when two files for one company would clash."""
    parts = [clean(person) or "CV", KINDS.get(kind, clean(kind) or "CV")]
    c = clean(strip_company_suffix(company))
    if c:
        parts.append(c)
    r = clean(role)
    if r and c:
        parts.append(r)
    t = clean(tag)
    stem = "_".join(parts)
    room = MAX_LEN - (len(t) + 1 if t else 0)
    if len(stem) > room:
        stem = stem[:max(room, 10)].rstrip("_")
    if t:
        stem = f"{stem}_{t}"
    ext = (ext or "").lstrip(".")
    return f"{stem}.{ext}" if ext else stem


REGISTRY = ".job-files.json"


def _registry(out_dir):
    return _read_json(os.path.join(out_dir, REGISTRY))


def job_key(url=None, company="", role=""):
    """Identity of a job: its url, else company+role (lower-case). '' when nothing is known."""
    u = str(url or "").strip()
    if u:
        return u
    c, r = str(company or "").strip().lower(), str(role or "").strip().lower()
    return f"{c}|{r}" if (c or r) else ""


def pick_tag(out_dir, person, company, key, role="", date=None, exts=("pdf", "html")):
    """Tag for the CV file name so a different job's file is never overwritten.
    '' = plain <Name>_CV_<Company>; else role, role+date, then a counter. The same job (same key) reuses its name."""
    import datetime
    reg = _registry(out_dir)
    stamp = date or datetime.date.today().strftime("%Y%m%d")
    cands = [""]
    if clean(role):
        cands.append(clean(role))
    cands.append("_".join(x for x in (clean(role), stamp) if x))
    cands += [f"{cands[-1]}_{n}" for n in range(2, 100)]
    for tag in cands:
        stem = download_name(person, company, "cv", ext="", tag=tag)
        exists = any(os.path.exists(os.path.join(out_dir, f"{stem}.{e}")) for e in exts)
        if not exists or (key and reg.get(stem) == key):
            return tag
    return cands[-1]


def register(out_dir, stem, key):
    """Remember which job a file stem belongs to (so rebuilding the same job overwrites, others do not)."""
    if not key:
        return
    reg = _registry(out_dir)
    reg[stem] = key
    try:
        with open(os.path.join(out_dir, REGISTRY), "w", encoding="utf-8") as f:
            json.dump(reg, f, indent=1)
    except OSError:
        pass


def content_disposition(filename, attachment=True):
    """Plain ASCII filename= plus RFC 5987 filename*=UTF-8'' when the name has non-ASCII letters."""
    ascii_name = unicodedata.normalize("NFKD", filename).encode("ascii", "ignore").decode()
    ascii_name = re.sub(r"[^A-Za-z0-9._-]", "_", ascii_name)
    if not ascii_name.strip("_."):
        ascii_name = "download" + os.path.splitext(filename)[1]
    out = f'{"attachment" if attachment else "inline"}; filename="{ascii_name}"'
    if ascii_name != filename:
        out += f"; filename*=UTF-8''{quote(filename, safe='')}"
    return out


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _profile_candidate_name(kit_dir):
    """candidate.name from <kit>/config/profile.yml (or the example file)."""
    for n in ("profile.yml", "profile.example.yml"):
        try:
            with open(os.path.join(kit_dir, "config", n), encoding="utf-8") as f:
                lines = f.read().splitlines()
        except OSError:
            continue
        inside = False
        for line in lines:
            if re.match(r"^candidate:\s*(#.*)?$", line):
                inside = True
                continue
            if inside:
                m = re.match(r'^\s+name:\s*"?([^"#\n]*?)"?\s*(#.*)?$', line)
                if m:
                    return m.group(1).strip()
                if line.strip() and not line.startswith(" "):
                    break
    return ""


def person_name(cv=None, kit_dir=None):
    """cv['name'] -> <kit>/data/cv.json name -> profile candidate.name -> 'CV'. kit_dir=None uses this repo."""
    root = kit_dir or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    name = str((cv or {}).get("name") or "").strip()
    if not name:
        name = str(_read_json(os.path.join(root, "data", "cv.json")).get("name") or "").strip()
    if not name:
        name = _profile_candidate_name(root)
    return name or "CV"
