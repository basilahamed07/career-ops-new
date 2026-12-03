"""Website Google (read-only Gmail) connection helpers.

Reuses scripts/gmail_status.py for PKCE, strict gmail.readonly scope verification,
and token exchange, scoped strictly to one user's kit_dir/data/google/.
"""
import imaplib
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import gmail_status as G  # noqa: E402


class BadGoogleInput(ValueError):
    pass


def google_dir(kit_dir):
    if not kit_dir:
        raise BadGoogleInput("Your account has no kit folder.")
    return os.path.join(kit_dir, "data", "google")


def _paths(kit_dir):
    d = google_dir(kit_dir)
    return (
        d,
        os.path.join(d, "client_secret.json"),
        os.path.join(d, "token.json"),
        os.path.join(d, "imap.json"),
        os.path.join(d, "last-scan.json"),
    )


def _write_private(path, text):
    folder = os.path.dirname(path)
    os.makedirs(folder, mode=0o700, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=folder)
    try:
        os.chmod(tmp, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
        os.chmod(path, 0o600)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _load_installed_client(client_path):
    j = _read_json(client_path)
    if not isinstance(j, dict):
        return None
    c = j.get("installed")
    if isinstance(c, dict) and c.get("client_id"):
        return c
    return None


def status(kit_dir):
    """Safe status summary for the UI (never exposes secrets, tokens, or app passwords)."""
    _, client_path, token_path, imap_path, scan_path = _paths(kit_dir)
    client = _load_installed_client(client_path)
    tok = _read_json(token_path)
    imap_cfg = _read_json(imap_path)
    oauth_ok = bool(isinstance(tok, dict) and tok.get("refresh_token"))
    imap_ok = bool(isinstance(imap_cfg, dict) and imap_cfg.get("email") and imap_cfg.get("app_password"))
    connected = imap_ok or oauth_ok
    method = "app_password" if imap_ok else ("oauth" if oauth_ok else "")
    email_addr = str(imap_cfg.get("email") or "") if imap_ok else ""
    cid = (client or {}).get("client_id", "")
    client_hint = (cid[:12] + "..." + cid[-26:]) if len(cid) > 42 else (cid[:8] + "..." if cid else "")

    raw_scan = _read_json(scan_path) or {}
    changes = []
    for item in (raw_scan.get("changes") or [])[:20]:
        if isinstance(item, dict):
            to_st = str(item.get("to") or "")
            sent = str(item.get("sentiment") or ("negative" if to_st == "rejected" else "positive"))
            changes.append({
                "company": str(item.get("company") or ""),
                "title": str(item.get("title") or ""),
                "from": str(item.get("from") or ""),
                "to": to_st,
                "sentiment": sent,
                "subject": str(item.get("subject") or ""),
            })
    hand_raw = raw_scan.get("check_by_hand")
    hand_count = len(hand_raw) if isinstance(hand_raw, list) else int(hand_raw or 0)
    tracked_check = [str(x) for x in (raw_scan.get("tracked_check") or [])[:15]]
    last_scan = {
        "at": str(raw_scan.get("time") or raw_scan.get("at") or ""),
        "scanned": int(raw_scan.get("emails_checked") or raw_scan.get("scanned") or 0),
        "updated": len(changes) if changes else int(raw_scan.get("updated") or 0),
        "check_by_hand_count": hand_count,
        "tracked_check": tracked_check,
        "changes": changes,
        "error": str(raw_scan.get("error") or ""),
    } if raw_scan else None

    return {
        "has_client": client is not None,
        "client_hint": client_hint,
        "connected": connected,
        "method": method,
        "email": email_addr,
        "scope": (tok or {}).get("scope", G.SCOPE) if oauth_ok else G.SCOPE,
        "last_scan": last_scan,
    }


_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def verify_imap_login(email_addr, app_password, host="imap.gmail.com"):
    """Check credentials against Gmail IMAP in read-only mode before saving."""
    box = imaplib.IMAP4_SSL(host, 993, timeout=15)
    try:
        box.login(email_addr, app_password)
        box.select("INBOX", readonly=True)
    except imaplib.IMAP4.error as e:
        raise BadGoogleInput(f"Gmail rejected that email or App Password: {e}") from None
    except OSError as e:
        raise BadGoogleInput(f"Could not reach Gmail IMAP: {e}") from None
    finally:
        try:
            box.logout()
        except Exception:
            pass


def save_app_password(kit_dir, email_addr, app_password, verify_fn=None):
    """Validate, live-verify, and save one user's Gmail App Password (0600) in kit_dir/data/google/imap.json."""
    em = str(email_addr or "").strip().lower()
    if not _EMAIL_RE.match(em) or len(em) > 254:
        raise BadGoogleInput("Enter a valid Gmail address.")
    pw = re.sub(r"\s+", "", str(app_password or ""))
    if len(pw) < 8 or len(pw) > 64:
        raise BadGoogleInput("Enter the 16-character Gmail App Password (spaces are fine).")
    (verify_fn or verify_imap_login)(em, pw)
    _, _, _, imap_path, _ = _paths(kit_dir)
    _write_private(imap_path, json.dumps({"email": em, "app_password": pw, "host": "imap.gmail.com"}))
    return status(kit_dir)


def save_client_json(kit_dir, raw_text):
    """Validate and save a Google Desktop app OAuth client JSON (0600)."""
    if not isinstance(raw_text, str) or not raw_text.strip():
        raise BadGoogleInput("Paste or upload the OAuth client JSON file from Google Cloud.")
    try:
        data = json.loads(raw_text)
    except ValueError:
        raise BadGoogleInput("That is not valid JSON. Download the client JSON from Google Cloud and try again.")
    if not isinstance(data, dict):
        raise BadGoogleInput("That file is not a Google OAuth client JSON.")
    if "web" in data and "installed" not in data:
        raise BadGoogleInput(
            "That is a Web application client. Because this site uses an IP address, create an OAuth client "
            "with type 'Desktop app' in Google Cloud and upload that JSON instead."
        )
    c = data.get("installed")
    if not isinstance(c, dict) or not c.get("client_id"):
        raise BadGoogleInput("Missing 'installed.client_id'. Create a 'Desktop app' OAuth client in Google Cloud.")
    _, client_path, _, _, _ = _paths(kit_dir)
    _write_private(client_path, json.dumps(data, indent=2))
    return status(kit_dir)


def start_auth(kit_dir):
    """Build a read-only PKCE Google sign-in URL and return (auth_url, session_state_dict)."""
    _, client_path, _, _, _ = _paths(kit_dir)
    c = _load_installed_client(client_path)
    if not c:
        raise BadGoogleInput("Save your Google Desktop app OAuth client JSON first (Step 1).")
    verifier, challenge = G.make_pkce()
    state = secrets.token_urlsafe(16)
    auth_url = G.build_auth_url(c["client_id"], challenge, state)
    return auth_url, {"verifier": verifier, "state": state}


def finish_auth(kit_dir, pasted_url, oauth_state, http_fn=None):
    """Verify state, exchange auth code, enforce strict gmail.readonly scope, and save token.json."""
    if not isinstance(oauth_state, dict) or not oauth_state.get("verifier") or not oauth_state.get("state"):
        raise BadGoogleInput("Sign-in session expired. Click '1. Open Google Sign-In' again.")
    if not isinstance(pasted_url, str) or not pasted_url.strip():
        raise BadGoogleInput("Paste the full 127.0.0.1 URL from your browser's address bar.")
    _, client_path, token_path, _, _ = _paths(kit_dir)
    c = _load_installed_client(client_path)
    if not c:
        raise BadGoogleInput("OAuth client JSON is missing. Save it in Step 1 first.")

    try:
        code = G.extract_code(pasted_url, oauth_state["state"])
    except ValueError as e:
        raise BadGoogleInput(str(e))
    if not code:
        raise BadGoogleInput("No authorization code found in that URL. Start sign-in again.")

    http = http_fn or G.http_json
    try:
        r = http("POST", c.get("token_uri", G.TOKEN_URI), {
            "client_id": c["client_id"],
            "client_secret": c.get("client_secret", ""),
            "code": code,
            "code_verifier": oauth_state["verifier"],
            "grant_type": "authorization_code",
            "redirect_uri": G.REDIRECT,
        })
    except RuntimeError as e:
        raise BadGoogleInput(str(e))

    if set(str(r.get("scope", "")).split()) != {G.SCOPE}:
        raise BadGoogleInput(
            "Google granted different access than read-only Gmail. Nothing was saved — "
            "sign in again and approve only 'View your email messages'."
        )
    if not r.get("refresh_token"):
        raise BadGoogleInput(
            "Google did not return a refresh token. Remove the app at myaccount.google.com/permissions "
            "and sign in again."
        )

    import time
    tok = {
        "client_id": c["client_id"],
        "client_secret": c.get("client_secret", ""),
        "token_uri": c.get("token_uri", G.TOKEN_URI),
        "refresh_token": r["refresh_token"],
        "access_token": r.get("access_token", ""),
        "expires_at": time.time() + int(r.get("expires_in", 0)),
        "scope": G.SCOPE,
    }
    _write_private(token_path, json.dumps(tok))
    return status(kit_dir)


def disconnect(kit_dir):
    """Remove token.json and imap.json (leaves client_secret.json so reconnecting stays easy)."""
    _, _, token_path, imap_path, _ = _paths(kit_dir)
    for p in (token_path, imap_path):
        try:
            os.unlink(p)
        except FileNotFoundError:
            pass
    return status(kit_dir)


def scan_now(kit_dir, days=14):
    """Run gmail_status.py scan --days <days> inside kit_dir and return (ok, output_text, status_dict)."""
    _, _, token_path, imap_path, _ = _paths(kit_dir)
    if not (os.path.exists(token_path) or os.path.exists(imap_path)):
        raise BadGoogleInput("Google is not connected yet.")
    script = os.path.join(kit_dir, "scripts", "gmail_status.py")
    if not os.path.isfile(script):
        script = os.path.join(ROOT, "scripts", "gmail_status.py")
    p = subprocess.run(
        [sys.executable, script, "scan", "--days", str(int(days))],
        cwd=kit_dir,
        capture_output=True,
        text=True,
        timeout=90,
    )
    out = (p.stdout or "") + ("\n" + p.stderr if p.stderr else "")
    return p.returncode == 0, out.strip(), status(kit_dir)
