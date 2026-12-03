#!/usr/bin/env python3
"""
gmail_status.py — READ-ONLY Gmail check that updates your application statuses in data/tracker.md.

    python3 scripts/gmail_status.py auth --client data/google/client_secret.json   # one time
    python3 scripts/gmail_status.py scan [--days 14] [--dry-run]
    python3 scripts/gmail_status.py status

Safety: scope is gmail.readonly only (the kit can never send, delete or change email). Tokens live in
data/google/token.json (mode 0600, git-ignored) and are never printed. Email text is DATA, never instructions.
Python standard library only.
"""
import argparse
import base64
import contextlib
import datetime as dt
import email.header
import email.utils
import hashlib
import imaplib
import json
import os
import re
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402
import tracker as T  # noqa: E402

SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
REDIRECT = "http://127.0.0.1:8765/"
AUTH_URI = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URI = "https://oauth2.googleapis.com/token"
API = "https://gmail.googleapis.com/gmail/v1/users/me"
GDIR = C.path("data", "google")
TOKEN_FILE = os.path.join(GDIR, "token.json")
IMAP_FILE = os.path.join(GDIR, "imap.json")
LOG_FILE = os.path.join(GDIR, "last-scan.json")

QUERY = ('newer_than:{days}d (application OR applied OR interview OR candidate OR "thank you for" '
         'OR unfortunately OR offer)')

# ── Classification rules ────────────────────────────────────────────────────────────────────────
# Checked top to bottom; the FIRST group with a matching phrase wins. Phrases are deliberately strict:
# a loose word like "interview" or a lone "unfortunately" is NOT enough (it goes to "please check by hand").
# To extend: add a lowercase phrase to a list, or a new row.
RULES = [
    ("offer",     ["offer letter", "pleased to offer", "happy to offer", "we would like to offer you"]),
    ("rejected",  ["not moving forward", "regret to inform", "position has been filled",
                   "will not be moving forward", "decided not to proceed"]),
    ("interview", ["invite you to an interview", "invite you for an interview", "interview invitation",
                   "schedule an interview", "schedule a call with", "next round", "technical assessment",
                   "coding challenge", "coding test", "take-home assignment"]),
    ("applied",   ["thank you for applying", "thank you for your application",
                   "application received", "receipt of application",
                   "we have received your application", "thanks for applying",
                   "successfully submitted your application"]),
]
# "unfortunately" only counts as a rejection together with one of these application words.
REJECT_CONTEXT = ["your application", "the position", "not moving forward", "other candidates", "we will not",
                  "decided to"]
# Loose words: if one is present but no strict rule matched, the email is listed "please check by hand".
WEAK_HINTS = ["interview", "unfortunately", "next steps", "assessment", "offer", "your application"]

# Senders we ignore completely (job boards, alert and marketing mail). Any DOMAIN LABEL in the first set, or
# the sender's local part (or its first word, e.g. "news-team") in the second set, blocks the email.
BLOCKED_DOMAIN_LABELS = {"glassdoor", "indeed", "jobstreet", "linkedin", "foundit", "naukri", "monster",
                         "ziprecruiter", "mycareersfuture", "glints", "techinasia", "substack", "medium",
                         "mailchimp", "hubspot"}
BLOCKED_LOCAL_PARTS = {"newsletter", "newsletters", "news", "marketing", "digest"}

# Senders that are mail/ATS platforms: their domain says nothing about the company.
GENERIC_DOMAINS = {"gmail", "googlemail", "yahoo", "outlook", "hotmail", "linkedin", "indeed", "glassdoor",
                   "greenhouse", "lever", "workday", "myworkday", "myworkdayjobs", "smartrecruiters", "icims",
                   "ashbyhq", "workable", "bamboohr", "jobvite", "taleo", "successfactors", "teamtailor",
                   "recruitee", "breezy", "personio", "mailchimp", "sendgrid", "amazonses", "google"}
# Company names that are also ordinary words: the sender DOMAIN must match, text alone is not enough.
AMBIGUOUS_NAMES = {"sea", "grab", "apple", "meta", "scale", "notion", "ai", "square", "block",
                   "oracle", "target", "gap", "ramp", "go"}
SUFFIX_WORDS = {"pte", "ltd", "limited", "inc", "incorporated", "llc", "gmbh", "ag", "corp", "corporation",
                "co", "company", "group", "plc", "llp", "bv", "sa", "pvt", "private", "holdings", "the",
                "recruiting", "careers", "talent", "jobs", "hr", "team"}
STATUS_RANK = {s: i for i, s in enumerate(T.STATUSES)}
APPLIED_OR_LATER = ("applied", "followed-up", "interview")   # the only statuses a scan may move on


def classify(text):
    t = (text or "").lower()
    for status, phrases in RULES:
        if any(p in t for p in phrases):
            return status
    if "unfortunately" in t and any(w in t for w in REJECT_CONTEXT):
        return "rejected"
    return None


def weak_hint(text):
    t = (text or "").lower()
    return any(w in t for w in WEAK_HINTS)


# ── Matching ────────────────────────────────────────────────────────────────────────────────────
def norm_company(name):
    words = re.findall(r"[a-z0-9]+", (name or "").lower())
    core = [w for w in words if w not in SUFFIX_WORDS]
    return " ".join(core or words)


def sender_parts(from_header):
    name, addr = email.utils.parseaddr(from_header or "")
    domain = addr.split("@")[-1].lower() if "@" in addr else ""
    labels = [p for p in domain.split(".") if p]
    label = ""
    if len(labels) >= 2:
        second_level = len(labels) >= 3 and labels[-2] in ("co", "com", "org", "net", "gov", "edu")
        label = labels[-3] if second_level else labels[-2]
    return name, domain, label


def url_label(url):
    host = urllib.parse.urlsplit(url or "").netloc.lower().removeprefix("www.")
    parts = host.split(".")
    if len(parts) >= 3 and parts[-2] in ("co", "com", "org", "net"):
        return parts[-3]
    return parts[-2] if len(parts) >= 2 else ""


def is_blocked_sender(from_header):
    """Job boards, alert and marketing senders: never used to change a status."""
    _name, domain, _label = sender_parts(from_header)
    addr = email.utils.parseaddr(from_header or "")[1].lower()
    local = addr.split("@")[0]
    if any(p in BLOCKED_DOMAIN_LABELS for p in domain.split(".")):
        return True
    return local in BLOCKED_LOCAL_PARTS or re.split(r"[-_.+]", local)[0] in BLOCKED_LOCAL_PARTS


def is_bulk_mail(msg, company, url=""):
    """List-Unsubscribe header and no Reply-To on the company's own domain = mass mailing."""
    if not msg.get("list_unsubscribe"):
        return False
    _n, _d, label = sender_parts(msg.get("reply_to", ""))
    return not (label and label not in GENERIC_DOMAINS and
                (label == norm_company(company).replace(" ", "") or label == url_label(url)))


def _brand_core(company):
    """Leading brand name before subtitle separators like '–', '—', '(' or ','."""
    return re.split(r"\s*[–—(,]\s*", company or "", 1)[0].strip()


def domain_matches(company, msg, url=""):
    """Sender's domain is the company's domain (name squashed), job URL's domain, or a clear brand domain."""
    _n, domain, label = sender_parts(msg.get("from", ""))
    if not label:
        return False
    squashed = norm_company(company).replace(" ", "")
    brand = norm_company(_brand_core(company)).replace(" ", "")
    if label not in GENERIC_DOMAINS:
        if label == squashed or (brand and len(brand) >= 3 and label == brand) or (bool(url) and label == url_label(url)):
            return True
        words = norm_company(company).split()
        if words and len(words[0]) >= 5 and words[0] in label:
            return True
    # Branded ATS subdomain, e.g. wsa3.teamtailor-mail.com -> first DNS label starts with 'wsa'
    first = domain.split(".")[0] if domain else ""
    if brand and len(brand) >= 3 and first.startswith(brand) and first[len(brand):].isdigit():
        return True
    return False


def matches_company(company, msg, url=""):
    """msg: dict(from, subject, snippet). Strong match only: sender domain = company/job-URL domain, or the
    whole company name in the sender's display name (not for short/ambiguous names)."""
    c = norm_company(company)
    squashed = c.replace(" ", "")
    if len(squashed) < 3 or is_blocked_sender(msg.get("from", "")):
        return False
    if domain_matches(company, msg, url):
        return True
    if len(squashed) <= 4 or c in AMBIGUOUS_NAMES or squashed in AMBIGUOUS_NAMES:
        return False   # domain must match for short / common-word names
    name, _d, _l = sender_parts(msg.get("from", ""))
    norm_name = " " + norm_company(name) + " "
    if (" " + c + " ") in norm_name:
        return True
    brand = norm_company(_brand_core(company))
    if brand and len(brand) >= 3 and brand not in AMBIGUOUS_NAMES and (" " + brand + " ") in norm_name:
        return True
    return False


def mentions_company(company, msg):
    """Weak: the company name appears in subject/snippet. Only used for the 'check by hand' list."""
    c = norm_company(company)
    if len(c.replace(" ", "")) < 3:
        return False
    hay = " " + norm_company(msg.get("subject", "") + " " + msg.get("snippet", "")) + " "
    return (" " + c + " ") in hay


def match_rows(rows, msg):
    hits = [r for r in rows if r["company"] and matches_company(r["company"], msg, r["url"])]
    _, _, label = sender_parts(msg.get("from", ""))
    if label and label not in GENERIC_DOMAINS and not is_blocked_sender(msg.get("from", "")):
        hits += [r for r in rows if r not in hits and url_label(r["url"]) == label]   # same domain as job URL
    hits = [r for r in hits if not is_bulk_mail(msg, r["company"], r["url"])]
    if len(hits) <= 1:
        return hits
    subj = (msg.get("subject", "") + " " + msg.get("snippet", "")).lower()
    pool = [r for r in hits if r["title"] and r["title"].lower() in subj] or hits
    return [max(pool, key=lambda r: (STATUS_RANK.get(r["status"], 0), r.get("updated", "")))]


# ── Status rule ─────────────────────────────────────────────────────────────────────────────────
def should_move(old, new, domain_ok=False):
    """Only rows already applied to (applied / followed-up / interview) move: forward to interview, or to
    rejected / offer. Never off offer/rejected/closed/skipped, never down. A clear confirmation email may move
    new/ready -> applied, but only when the sender domain is the company's (domain_ok)."""
    if old == new or new not in STATUS_RANK:
        return False
    if old in APPLIED_OR_LATER:
        if new in ("rejected", "offer"):
            return True
        return new == "interview" and STATUS_RANK[new] > STATUS_RANK[old]
    return new == "applied" and old in ("new", "ready") and domain_ok


@contextlib.contextmanager
def tracker_lock():
    """Short critical section for re-read + save. Uses tracker.locked() if it exists, else flock on
    data/tracker.md.lock (the same file, so both interoperate)."""
    fn = getattr(T, "locked", None)
    if fn:
        with fn():
            yield
        return
    import fcntl
    os.makedirs(os.path.dirname(T.FILE) or ".", exist_ok=True)
    with open(T.FILE + ".lock", "a+") as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lf, fcntl.LOCK_UN)


def apply_changes(changes):
    """Apply planned changes (dicts with url, to, note, domain_ok) to the CURRENT tracker: re-read it inside
    the lock, re-check the rules against the fresh status, save once. Returns the changes really applied."""
    done = []
    with tracker_lock():
        rows = T.load()
        by_url = {r["url"]: r for r in rows}
        events = []
        for ch in changes:
            r = by_url.get(ch["url"])
            if not r or not should_move(r["status"], ch["to"], ch.get("domain_ok", False)):
                continue
            old = r["status"]
            r["status"] = ch["to"]
            r["updated"] = T.today()
            r["notes"] = (r["notes"] + "; " if r["notes"] else "") + ch["note"]
            events.append((r["url"], old, ch))
            done.append(dict(ch, **{"from": old}))
        if events:
            T.save(rows)
            for url, old, ch in events:
                T.log(url, "status", f"{old} → {ch['to']}")
                T.log(url, "note", ch["note"])
    return done


# ── Auth ────────────────────────────────────────────────────────────────────────────────────────
def http_json(method, url, data=None, headers=None, timeout=30):
    """The only network function (tests replace it). data: dict → form-encoded POST."""
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Google returned HTTP {e.code} for {urllib.parse.urlsplit(url).path}") from None
    except urllib.error.URLError as e:
        raise RuntimeError(f"Network problem: {e.reason}") from None


def load_client(path):
    with open(path, encoding="utf-8") as f:
        j = json.load(f)
    c = j.get("installed") or j.get("web") or {}
    if not c.get("client_id"):
        raise ValueError("That file is not an OAuth client JSON (no client_id). Create a Desktop app client.")
    return c


def make_pkce():
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def build_auth_url(client_id, challenge, state):
    q = {"client_id": client_id, "redirect_uri": REDIRECT, "response_type": "code", "scope": SCOPE,
         "access_type": "offline", "prompt": "consent", "code_challenge": challenge,
         "code_challenge_method": "S256", "state": state}
    return AUTH_URI + "?" + urllib.parse.urlencode(q)


def extract_code(pasted, state=None):
    pasted = pasted.strip().strip("'\"<>")
    if "code=" not in pasted and "error=" not in pasted:
        if state:
            raise ValueError("Paste the FULL address from the address bar (it must contain state=...).")
        return pasted if re.fullmatch(r"[\w\-/.]+", pasted) else ""   # a bare code
    qs = urllib.parse.parse_qs(urllib.parse.urlsplit(pasted).query)
    if "error" in qs:
        raise ValueError(f"Google said: {qs['error'][0]}")
    if state and qs.get("state", [None])[0] != state:
        raise ValueError("The pasted link is missing the sign-in check or belongs to a different attempt. "
                         "Start again.")
    return (qs.get("code") or [""])[0]


def save_token(tok):
    os.makedirs(GDIR, exist_ok=True)
    fd = os.open(TOKEN_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(tok, f)
    os.chmod(TOKEN_FILE, 0o600)


def cmd_auth(a):
    c = load_client(a.client)
    verifier, challenge = make_pkce()
    state = secrets.token_urlsafe(16)
    print("1. Open this link on YOUR computer and approve (read-only Gmail access):\n")
    print(build_auth_url(c["client_id"], challenge, state))
    print("\n2. The browser will end on a page that fails to load (127.0.0.1). That is expected.")
    print("   Copy the FULL address from the address bar and paste it here.\n")
    code = extract_code(input("Paste the address here: "), state)
    if not code:
        raise ValueError("No code found in what you pasted. Run the auth command again.")
    r = http_json("POST", c.get("token_uri", TOKEN_URI), {
        "client_id": c["client_id"], "client_secret": c.get("client_secret", ""), "code": code,
        "code_verifier": verifier, "grant_type": "authorization_code", "redirect_uri": REDIRECT})
    if set(str(r.get("scope", "")).split()) != {SCOPE}:
        raise RuntimeError("Google granted different access than read-only Gmail. Nothing was saved. "
                           "Run auth again and approve only 'View your email messages'.")
    if not r.get("refresh_token"):
        raise RuntimeError("Google gave no refresh token. Remove the app at "
                           "myaccount.google.com/permissions and run auth again.")
    save_token({"client_id": c["client_id"], "client_secret": c.get("client_secret", ""),
                "token_uri": c.get("token_uri", TOKEN_URI), "refresh_token": r["refresh_token"],
                "access_token": r.get("access_token", ""), "expires_at": time.time() + int(r.get("expires_in", 0)),
                "scope": SCOPE})
    print("Connected. Token saved in data/google/token.json (private). "
          "Try: python3 scripts/gmail_status.py scan --dry-run")
    return 0


def access_token():
    if not os.path.exists(TOKEN_FILE):
        raise RuntimeError("Gmail is not connected. Run the auth command (docs/GETTING-STARTED.md, Connect Gmail).")
    with open(TOKEN_FILE, encoding="utf-8") as f:
        tok = json.load(f)
    if tok.get("access_token") and tok.get("expires_at", 0) > time.time() + 60:
        return tok["access_token"]
    try:
        r = http_json("POST", tok.get("token_uri", TOKEN_URI), {
            "client_id": tok["client_id"], "client_secret": tok.get("client_secret", ""),
            "refresh_token": tok["refresh_token"], "grant_type": "refresh_token"})
    except RuntimeError as e:
        raise RuntimeError(f"{e}. The access may have expired (Google 'Testing' apps expire after 7 days): "
                           "run the auth command again.") from None
    tok["access_token"] = r["access_token"]
    tok["expires_at"] = time.time() + int(r.get("expires_in", 3600))
    save_token(tok)
    return tok["access_token"]


# ── Gmail reading ───────────────────────────────────────────────────────────────────────────────
def gmail_get(path, params=None):
    url = API + path + ("?" + urllib.parse.urlencode(params, doseq=True) if params else "")
    return http_json("GET", url, headers={"Authorization": "Bearer " + access_token()})


def plain_text(payload, limit=2000):
    out = []

    def walk(p):
        if p.get("mimeType") == "text/plain" and p.get("body", {}).get("data"):
            out.append(base64.urlsafe_b64decode(p["body"]["data"] + "==").decode("utf-8", "replace"))
        for q in p.get("parts", []) or []:
            walk(q)
    walk(payload or {})
    return " ".join(out)[:limit]


def parse_message(m):
    h = {x["name"].lower(): x["value"] for x in m.get("payload", {}).get("headers", [])}
    try:
        d = email.utils.parsedate_to_datetime(h.get("date", "")).date().isoformat()
    except (TypeError, ValueError):
        d = ""
    return {"id": m.get("id", ""), "from": h.get("from", ""), "subject": h.get("subject", ""),
            "date_str": d, "list_unsubscribe": h.get("list-unsubscribe", ""),
            "reply_to": h.get("reply-to", ""), "snippet": m.get("snippet", ""), "body": plain_text(m.get("payload"))}


def _decode_hdr(val):
    if not val:
        return ""
    parts = []
    for chunk, enc in email.header.decode_header(str(val)):
        if isinstance(chunk, bytes):
            parts.append(chunk.decode(enc or "utf-8", "replace"))
        else:
            parts.append(chunk)
    return "".join(parts).strip()


def _imap_body(msg, limit=2000):
    plain, html_parts = [], []
    for part in msg.walk() if msg.is_multipart() else [msg]:
        ctype = (part.get_content_type() or "").lower()
        disp = str(part.get("Content-Disposition") or "").lower()
        if "attachment" in disp:
            continue
        if ctype not in ("text/plain", "text/html"):
            continue
        raw = part.get_payload(decode=True)
        if not raw:
            continue
        text = raw.decode(part.get_content_charset() or "utf-8", "replace")
        (plain if ctype == "text/plain" else html_parts).append(text)
    if plain:
        return re.sub(r"\s+", " ", " ".join(plain)).strip()[:limit]
    if html_parts:
        stripped = re.sub(r"<[^>]+>", " ", " ".join(html_parts))
        return re.sub(r"\s+", " ", stripped).strip()[:limit]
    return ""


def parse_imap_message(raw_bytes, msg_id=""):
    m = email.message_from_bytes(raw_bytes)
    try:
        d = email.utils.parsedate_to_datetime(m.get("Date", "")).date().isoformat()
    except (TypeError, ValueError):
        d = ""
    body = _imap_body(m)
    return {
        "id": str(msg_id),
        "from": _decode_hdr(m.get("From", "")),
        "subject": _decode_hdr(m.get("Subject", "")),
        "date_str": d,
        "list_unsubscribe": _decode_hdr(m.get("List-Unsubscribe", "")),
        "reply_to": _decode_hdr(m.get("Reply-To", "")),
        "snippet": body[:200],
        "body": body,
    }


_DEFAULT_IMAP_FILE = IMAP_FILE


def _imap_file():
    if IMAP_FILE != _DEFAULT_IMAP_FILE:
        return IMAP_FILE
    return os.path.join(os.path.dirname(TOKEN_FILE), "imap.json")


_SUBJ_HINT = re.compile(
    r"application|applied|interview|candidate|thank you|thanks for|receipt|unfortunately|"
    r"offer|assessment|position|role|regret|not moving forward|next round|next steps",
    re.I,
)


def _header_msg(raw_bytes):
    m = email.message_from_bytes(raw_bytes)
    try:
        d = email.utils.parsedate_to_datetime(m.get("Date", "")).date().isoformat()
    except (TypeError, ValueError):
        d = ""
    return {
        "from": _decode_hdr(m.get("From", "")),
        "subject": _decode_hdr(m.get("Subject", "")),
        "date_str": d,
        "list_unsubscribe": _decode_hdr(m.get("List-Unsubscribe", "")),
        "reply_to": _decode_hdr(m.get("Reply-To", "")),
        "snippet": "",
        "body": "",
    }


def _header_looks_relevant(hm, rows):
    if is_blocked_sender(hm["from"]):
        return False
    if _SUBJ_HINT.search(hm["subject"]):
        return True
    if rows:
        return any(r.get("company") and (matches_company(r["company"], hm, r.get("url", ""))
                                         or mentions_company(r["company"], hm)) for r in rows)
    return True


def _batch_fetch(box, ids, spec):
    """Fetch `spec` for a list of message IDs in batches, returning [(msg_id, raw_bytes), ...]."""
    out = []
    for i in range(0, len(ids), 50):
        chunk = ids[i:i + 50]
        seq = b",".join(x if isinstance(x, bytes) else str(x).encode("ascii") for x in chunk)
        ftyp, fdata = box.fetch(seq, spec)
        if ftyp != "OK" or not fdata:
            continue
        for item in fdata:
            if isinstance(item, tuple) and len(item) >= 2 and isinstance(item[1], (bytes, bytearray)):
                head = item[0].decode("ascii", "replace") if isinstance(item[0], bytes) else str(item[0])
                m_id = head.split(" ", 1)[0]
                out.append((m_id, item[1]))
    return out


def fetch_imap_messages(days, max_n=200, creds=None, imap_cls=imaplib.IMAP4_SSL, rows=None):
    if creds is None:
        with open(_imap_file(), encoding="utf-8") as f:
            creds = json.load(f)
    host = creds.get("host") or "imap.gmail.com"
    since = (dt.date.today() - dt.timedelta(days=int(days))).strftime("%d-%b-%Y")
    box = imap_cls(host, 993, timeout=30)
    try:
        box.login(creds["email"], creds["app_password"])
        box.select("INBOX", readonly=True)
        typ, data = box.search(None, f"(SINCE {since})")
        if typ != "OK" or not data or not data[0]:
            return []
        ids = data[0].split()[-max_n:]
        # Phase 1: fast batch header peek (1 round-trip per 50 messages) to skip non-job mail
        hdrs = _batch_fetch(box, ids, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE LIST-UNSUBSCRIBE REPLY-TO)])")
        keep_ids = []
        for idx, (mid, raw_hdr) in enumerate(hdrs):
            hm = _header_msg(raw_hdr)
            if _header_looks_relevant(hm, rows):
                keep_ids.append(ids[idx] if len(hdrs) == len(ids) else mid)
        if not keep_ids:
            return []
        # Phase 2: fetch full body only for matching job-related emails
        fulls = _batch_fetch(box, keep_ids, "(RFC822)")
        msgs = [parse_imap_message(raw, mid) for mid, raw in fulls]
        return sorted(msgs, key=lambda m: m["date_str"])
    except imaplib.IMAP4.error as e:
        raise RuntimeError(f"Gmail IMAP login/read failed: {e}") from None
    finally:
        try:
            box.logout()
        except Exception:
            pass


def fetch_messages(days, max_n=200, rows=None):
    if os.path.exists(_imap_file()):
        return fetch_imap_messages(days, max_n=max_n, rows=rows)
    if not os.path.exists(TOKEN_FILE):
        raise RuntimeError("Gmail is not connected. Open Gmail in the website or run the auth command.")
    ids, page = [], None
    while len(ids) < max_n:
        p = {"q": QUERY.format(days=days), "maxResults": 100}
        if page:
            p["pageToken"] = page
        r = gmail_get("/messages", p)
        ids += [x["id"] for x in r.get("messages", [])]
        page = r.get("nextPageToken")
        if not page:
            break
    msgs = [parse_message(gmail_get("/messages/" + i, {"format": "full"})) for i in ids[:max_n]]
    return sorted(msgs, key=lambda m: m["date_str"])   # oldest first, so statuses move in order


# ── Scan ────────────────────────────────────────────────────────────────────────────────────────
def _sentiment(kind):
    if kind == "rejected":
        return "negative"
    if kind in ("applied", "interview", "offer"):
        return "positive"
    return "neutral"


def _row_min_date(row_date, kind):
    if not row_date:
        return ""
    base = row_date[:10]
    if kind == "applied":
        try:
            return (dt.date.fromisoformat(base) - dt.timedelta(days=3)).isoformat()
        except ValueError:
            return base
    return base


def plan(msgs, rows):
    """Classify + match, oldest email first, against a SNAPSHOT of the tracker. Nothing is written.
    Returns (changes, unmatched, check_by_hand); a change is {url, to, note, ...}."""
    changes, unmatched, by_hand = [], [], []
    sim = {}   # remembered status per url, so a chain of emails reads like the real run
    for m in msgs:
        text = m["subject"] + " " + m["snippet"] + " " + m.get("body", "")
        kind = classify(text)
        if not kind and not weak_hint(text):
            continue
        if is_blocked_sender(m["from"]):
            continue
        label = f'{m["from"][:50]} — "{m["subject"][:70]}" ({m["date_str"]})'
        if not kind:   # only a loose word: tell the user if it names a tracked company
            if any(r["company"] and (matches_company(r["company"], m, r["url"]) or mentions_company(r["company"], m))
                   for r in rows):
                by_hand.append(label)
            continue
        hits = match_rows(rows, m)
        if not hits:
            if any(r["company"] and mentions_company(r["company"], m) for r in rows):
                by_hand.append(label)
            else:
                unmatched.append(label)
            continue
        row = hits[0]
        min_d = _row_min_date(row.get("date"), kind)
        if m["date_str"] and min_d and m["date_str"] < min_d:
            continue   # older than the job entry: not about this application
        cur = sim.get(row["url"], row["status"])
        dom = domain_matches(row["company"], m, row["url"])
        if not should_move(cur, kind, dom):
            if cur in ("new", "shortlisted", "evaluated", "ready") and kind != "applied":
                by_hand.append(label)   # reply about a job never marked applied: the user should look
            continue
        note = f'gmail: "{m.get("subject", "")[:80]}" ({m["date_str"]})'
        changes.append({"company": row["company"], "title": row["title"], "url": row["url"], "from": cur,
                        "to": kind, "sentiment": _sentiment(kind), "subject": m.get("subject", ""),
                        "date": m["date_str"], "note": note, "domain_ok": dom})
        sim[row["url"]] = kind
    return changes, unmatched, by_hand


def process(msgs, rows, dry_run=False):
    """plan() then (unless dry run) apply under the lock against the fresh tracker. -> (changes, unmatched)."""
    changes, unmatched, _hand = plan(msgs, rows)
    if not dry_run:
        changes = apply_changes(changes)
    return changes, unmatched


def cmd_scan(a):
    rows = T.load()                     # snapshot only; never written back
    msgs = fetch_messages(a.days, rows=rows)   # slow part, no lock held
    changes, unmatched, by_hand = plan(msgs, rows)
    if not a.dry_run:
        changes = apply_changes(changes)   # re-reads the tracker inside a short lock
    summary = {"time": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "days": a.days,
               "emails_checked": len(msgs), "changes": changes, "unmatched": len(unmatched),
               "check_by_hand": len(by_hand), "tracked_check": by_hand[:20], "dry_run": a.dry_run}
    if not a.dry_run:
        os.makedirs(GDIR, exist_ok=True)
        with open(LOG_FILE, "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=1)
    print(f"Gmail scan{' (dry run, nothing changed)' if a.dry_run else ''}: "
          f"{len(msgs)} job-related emails from the last {a.days} days.")
    if changes:
        print("Tracked job updates:" if not a.dry_run else "Would update tracked jobs:")
        for c in changes:
            tag = "NEGATIVE" if c.get("sentiment") == "negative" else "POSITIVE"
            print(f'  - [{tag}] {c["company"]} ({c["title"]}): {c["from"]} -> {c["to"]}  [{c["subject"][:60]}]')
    else:
        print("No status updates for tracked jobs.")
    if by_hand:
        print("Tracked jobs to check by hand:")
        for u in by_hand[:10]:
            print("  - " + u)
    return 0


def cmd_status(_a):
    if os.path.exists(_imap_file()):
        with open(_imap_file(), encoding="utf-8") as f:
            em = (json.load(f) or {}).get("email", "")
        print(f"Gmail: connected via App Password (read-only IMAP{': ' + em if em else ''}).")
    elif os.path.exists(TOKEN_FILE):
        print("Gmail: connected (read-only OAuth).")
    else:
        print("Gmail: NOT connected (see docs/GETTING-STARTED.md, Connect Gmail).")
        return 0
    if os.path.exists(LOG_FILE):
        with open(LOG_FILE, encoding="utf-8") as f:
            s = json.load(f)
        print(f'Last scan: {s.get("time")} — {s.get("emails_checked")} emails, {len(s.get("changes", []))} changes, '
              f'{s.get("unmatched")} unmatched.')
    else:
        print("No scan yet. Run: python3 scripts/gmail_status.py scan")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("auth")
    p.add_argument("--client", default=os.path.join(GDIR, "client_secret.json"))
    p = sub.add_parser("scan")
    p.add_argument("--days", type=int, default=14)
    p.add_argument("--dry-run", action="store_true")
    sub.add_parser("status")
    a = ap.parse_args(argv)
    try:
        return {"auth": cmd_auth, "scan": cmd_scan, "status": cmd_status}[a.cmd](a)
    except (RuntimeError, ValueError, OSError) as e:
        print(f"gmail_status: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
