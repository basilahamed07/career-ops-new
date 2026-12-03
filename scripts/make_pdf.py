#!/usr/bin/env python3
"""
make_pdf.py — country-styled, ATS-friendly CV and cover-letter PDFs.

    python scripts/make_pdf.py --cv data/applications/2026-11-20-acme/cv.json --country germany
    python scripts/make_pdf.py --cv <cv.json> --cover <cover.json> --country uk --keywords "RAG,LLM,AWS"
    python scripts/make_pdf.py --cv templates/cv/cv.example.json --country usa        # try it
    python scripts/make_pdf.py --cv <cv.json> --country uk --theme modern              # pick a design

Design themes (--theme, or `cv_theme:` in config/profile.yml): default, modern, compact, executive,
leadership, jake. A theme only changes the look (fonts, colours, spacing) — CSS in templates/cv/themes/.
Country rules always win: paper size, photo, date format, the German tabular layout and section titles.
"leadership" also moves the skills block above the work experience.

Country rules (photo, personal details, page size, layout, letter format) come from
templates/cv/country-styles.json. Text stays selectable (ATS-safe), single column.

PDF engine — the first one found is used:
  1. Chrome / Chromium / Edge (headless)       2. Playwright (pip install playwright; playwright install chromium)
  3. wkhtmltopdf                               4. WeasyPrint (pip install weasyprint)
If none is found, the HTML is saved — open it in a browser and "Print → Save as PDF".

Checks after building (printed as warnings):
  • facts: tailored CV vs. your master data/cv.json — same employers/titles/dates, no new numbers or skills
  • ATS: text is extractable, name/email/sections present, page count, keyword coverage (--keywords)
"""
import argparse
import base64
import datetime as dt
import html
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402
import cv_quality as Q  # noqa: E402
import filenames as FN  # noqa: E402

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
MONTHS_DE = ["Jan.", "Feb.", "März", "Apr.", "Mai", "Juni", "Juli", "Aug.", "Sep.", "Okt.", "Nov.", "Dez."]

HEADINGS = {
    "en": {"summary": "Professional Summary", "skills": "Skills", "experience": "Work Experience",
           "projects": "Projects", "education": "Education", "certifications": "Certifications",
           "personal": "Personal Details", "languages": "Languages", "date_of_birth": "Date of birth",
           "nationality": "Nationality", "visa_status": "Work authorisation", "notice_period": "Notice period"},
    "de": {"summary": "Profil", "skills": "Kenntnisse", "experience": "Berufserfahrung", "projects": "Projekte",
           "education": "Ausbildung", "certifications": "Zertifikate", "personal": "Persönliche Daten",
           "languages": "Sprachen", "date_of_birth": "Geburtsdatum", "nationality": "Staatsangehörigkeit",
           "visa_status": "Aufenthaltsstatus", "notice_period": "Kündigungsfrist"},
}


# ── style helpers ────────────────────────────────────────────────────────
def load_style(country):
    styles = json.loads(C.read_text("templates/cv/country-styles.json"))
    base = dict(styles["default"])
    over = styles.get(country, {})
    if country not in styles:
        print(f"⚠️  No CV style for '{country}' — using the international default.")
    cover = dict(base["cover"])
    cover.update(over.get("cover", {}))
    base.update(over)
    base["cover"] = cover
    return base


def pick(value, lang):
    """Style values may be plain or {'en':…, 'de':…}."""
    if isinstance(value, dict):
        return value.get(lang) or value.get("en") or ""
    return value or ""


def esc(s):
    """Escape, then allow **bold**."""
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", html.escape(str(s or "")))


def fmt_date(s, style, lang):
    if not s:
        return ""
    if str(s).lower() in ("present", "current", "now", "heute"):
        return pick(style.get("present", "Present"), lang)
    m = re.match(r"(\d{4})(?:-(\d{1,2}))?", str(s))
    if not m:
        return esc(s)
    y, mo = m.group(1), m.group(2)
    if not mo:
        return y
    mo = int(mo)
    if style.get("date_format") == "MM/YYYY":
        return f"{mo:02d}/{y}"
    return f"{(MONTHS_DE if lang == 'de' else MONTHS)[mo - 1]} {y}"


def span(item, style, lang):
    a, b = fmt_date(item.get("start"), style, lang), fmt_date(item.get("end"), style, lang)
    return f"{a} – {b}" if a and b else a or b


def photo_tag(cv, style):
    p = (cv.get("personal") or {}).get("photo")
    if not p:
        return ""
    if style["photo"] == "no":
        print(f"ℹ️  Photo left out: not used on {style['label']} CVs.")
        return ""
    full = p if os.path.isabs(p) else C.path(p)
    if not os.path.exists(full):
        print(f"⚠️  Photo not found: {p} — left out.")
        return ""
    mime = mimetypes.guess_type(full)[0] or "image/jpeg"
    with open(full, "rb") as f:
        data = base64.b64encode(f.read()).decode()
    return f'<img class="photo" src="data:{mime};base64,{data}" alt="">'


# ── design themes ────────────────────────────────────────────────────────
THEMES = ("default", "modern", "compact", "executive", "leadership", "jake")
SKILLS_FIRST = {"leadership"}   # themes that put skills (core competencies) before experience


def resolve_theme(cli_value=None):
    """--theme beats config/profile.yml `cv_theme:`; unknown names fall back to default with a warning."""
    name, source = cli_value, "--theme"
    if not name:
        try:
            name, source = C.profile_value("cv_theme"), "config/profile.yml cv_theme"
        except Exception:  # noqa: BLE001 — no profile file is fine
            name = None
    name = (name or "default").strip().lower()
    if name not in THEMES:
        print(f"⚠️  Unknown CV theme '{name}' ({source}) — using default. Choices: {', '.join(THEMES)}.")
        return "default"
    return name


def theme_css(theme):
    """The theme's CSS file (empty for default or a missing file)."""
    if not theme or theme == "default":
        return ""
    p = C.path("templates", "cv", "themes", f"{theme}.css")
    if not os.path.exists(p):
        print(f"⚠️  Theme file missing: templates/cv/themes/{theme}.css — using the default look.")
        return ""
    with open(p, encoding="utf-8") as f:
        return f.read()


def country_lock_css(style):
    """Added AFTER the theme so country rules win (paper size, German tabular layout, photo box)."""
    size = "letter" if style["paper"].lower() == "letter" else "A4"
    return f"""
/* country rules win over the theme */
@page {{ size: {size}; }}
.grid {{ display: grid !important; grid-template-columns: 30mm 1fr !important; column-gap: 6mm; }}
.grid > .when {{ white-space: normal; }}
.kv {{ display: grid !important; grid-template-columns: 40mm 1fr !important; }}
.photo {{ float: right; width: 30mm; height: 38mm; object-fit: cover; }}
"""


# ── CSS ──────────────────────────────────────────────────────────────────
def css(style, kind):
    size = "letter" if style["paper"].lower() == "letter" else "A4"
    return f"""
@page {{ size: {size}; margin: 14mm 15mm 14mm 15mm; }}
* {{ box-sizing: border-box; }}
body {{ font-family: "Liberation Sans", "Helvetica Neue", Arial, "DejaVu Sans", sans-serif; font-size: 10.2pt;
       line-height: 1.38; color: #1d1d1f; margin: 0; }}
h1 {{ font-size: 21pt; margin: 0 0 2px 0; letter-spacing: .2px; }}
.headline {{ font-size: 11pt; color: #2b5d7d; margin-bottom: 4px; font-weight: 600; }}
.contact {{ font-size: 9.2pt; color: #333; }}
.contact span + span::before {{ content: " · "; color: #888; }}
.rule {{ height: 2px; background: #2b5d7d; margin: 8px 0 6px 0; }}
h2 {{ font-size: 10.5pt; text-transform: uppercase; letter-spacing: .08em; color: #2b5d7d; margin: 11px 0 4px 0;
      border-bottom: 1px solid #c9d6df; padding-bottom: 2px; page-break-after: avoid; }}
.entry {{ margin: 0 0 7px 0; page-break-inside: avoid; }}
.row {{ display: flex; justify-content: space-between; gap: 12px; }}
.title {{ font-weight: 700; }}
.org {{ color: #333; }}
.about {{ color: #444; font-size: 9.6pt; margin: 1px 0 2px 0; }}
.group {{ margin: 4px 0 0 0; }}
.gname {{ font-weight: 700; }}
.group ul {{ margin-top: 1px; }}
.when {{ color: #555; white-space: nowrap; font-size: 9.4pt; }}
ul {{ margin: 2px 0 0 0; padding-left: 15px; }}
li {{ margin: 1px 0; }}
p {{ margin: 0 0 6px 0; }}
.skills div {{ margin: 1px 0; }}
.photo {{ float: right; width: 30mm; height: 38mm; object-fit: cover; margin: 0 0 6px 10px; border-radius: 2px; }}
.grid {{ display: grid; grid-template-columns: 30mm 1fr; column-gap: 6mm; row-gap: 5px; }}
.grid .when {{ white-space: normal; }}
.kv {{ display: grid; grid-template-columns: 40mm 1fr; row-gap: 1px; }}
.signoff {{ margin-top: 18px; }}
.sigline {{ margin-top: 26px; border-top: 1px solid #999; width: 60mm; padding-top: 2px; font-size: 9pt; color: #555; }}
/* cover letter */
.letter {{ font-size: 10.8pt; line-height: 1.5; }}
.sender {{ font-size: 9.2pt; color: #333; margin-bottom: 14mm; }}
.recipient {{ min-height: 30mm; margin-bottom: 8mm; }}
.dateline {{ margin-bottom: 8mm; }}
.dateline.right {{ text-align: right; }}
.subject {{ font-weight: 700; margin-bottom: 6mm; }}
.letter p {{ margin: 0 0 9px 0; }}
.closing {{ margin-top: 12px; }}
.signame {{ margin-top: 14mm; }}
"""


# ── CV HTML ──────────────────────────────────────────────────────────────
def personal_block(cv, style, lang, H):
    per = cv.get("personal") or {}
    rows = []
    for key in style.get("personal", []):
        if key == "languages":
            langs = per.get("languages") or []
            if langs:
                val = ", ".join(f"{esc(x.get('language'))} ({esc(x.get('level'))})" if x.get("level")
                                else esc(x.get("language")) for x in langs)
                rows.append((H["languages"], val))
        elif per.get(key):
            rows.append((H[key], esc(per[key])))
    if not rows:
        return ""
    body = "".join(f"<div><strong>{k}</strong></div><div>{v}</div>" for k, v in rows)
    return f'<h2>{H["personal"]}</h2><div class="kv">{body}</div>'


def cv_html(cv, style, theme="default"):
    theme = theme if theme in THEMES else "default"
    lang = cv.get("language", "en") if cv.get("language") in HEADINGS else "en"
    H = HEADINGS[lang]
    tabular = style.get("layout") == "tabular"
    c = cv.get("contact") or {}
    contact = "".join(f"<span>{esc(c[k])}</span>" for k in ("location", "phone", "email", "linkedin", "github", "website")
                      if c.get(k))
    title = pick(style.get("doc_title", ""), lang)
    parts = [photo_tag(cv, style)]
    if title:
        parts.append(f'<div class="when" style="text-transform:uppercase;letter-spacing:.12em">{esc(title)}</div>')
    parts.append(f"<h1>{esc(cv.get('name'))}</h1>")
    if cv.get("headline"):
        parts.append(f'<div class="headline">{esc(cv["headline"])}</div>')
    parts.append(f'<div class="contact">{contact}</div><div class="rule"></div>')

    if tabular:
        parts.append(personal_block(cv, style, lang, H))
    if cv.get("summary"):
        parts.append(f'<h2>{H["summary"]}</h2><p class="summary">{esc(cv["summary"])}</p>')

    def group_html(g):
        gb = "".join(f"<li>{esc(b)}</li>" for b in g.get("bullets", []) if b)
        return (f'<div class="group"><div class="row"><div class="gname">{esc(g.get("name"))}</div>'
                f'<div class="when">{span(g, style, lang)}</div></div>{"<ul>" + gb + "</ul>" if gb else ""}</div>')

    def entries(items, head, line1, line2):
        if not items:
            return ""
        out = [f"<h2>{head}</h2>"]
        if tabular:
            out.append('<div class="grid">')
        for it in items:
            bullets = "".join(f"<li>{esc(b)}</li>" for b in it.get("bullets", []) if b)
            details = f"<div>{esc(it['details'])}</div>" if it.get("details") else ""
            about = f'<div class="about"><em>{esc(it["about"])}</em></div>' if it.get("about") else ""
            groups = "".join(group_html(g) for g in it.get("groups") or [])
            tail = f'{details}{about}{"<ul>" + bullets + "</ul>" if bullets else ""}{groups}'
            if tabular:
                out.append(f'<div class="when">{span(it, style, lang)}</div><div class="entry">'
                           f'<div class="title">{line1(it)}</div><div class="org">{line2(it)}</div>{tail}</div>')
            else:
                out.append(f'<div class="entry"><div class="row"><div class="title">{line1(it)}</div>'
                           f'<div class="when">{span(it, style, lang)}</div></div>'
                           f'<div class="org">{line2(it)}</div>{tail}</div>')
        if tabular:
            out.append("</div>")
        return "".join(out)

    sk = cv.get("skills") or []
    skills_html = ""
    if sk:
        skills_html = f'<h2>{H["skills"]}</h2><div class="skills">' + "".join(
            f"<div><strong>{esc(g.get('group'))}:</strong> {esc(', '.join(g.get('items', [])))}</div>" for g in sk) + "</div>"

    if theme in SKILLS_FIRST:   # leadership: core competencies before the chronology
        parts.append(skills_html.replace('<div class="skills">', '<div class="skills competencies">', 1))
    parts.append(entries(cv.get("experience"), H["experience"],
                         lambda e: esc(e.get("title")),
                         lambda e: esc(", ".join(x for x in (e.get("company"), e.get("location")) if x))))
    parts.append(entries(cv.get("projects"), H["projects"],
                         lambda p: esc(p.get("name")),
                         lambda p: esc(" · ".join(x for x in (", ".join(p.get("tech", [])), p.get("link")) if x))))
    if theme not in SKILLS_FIRST:
        parts.append(skills_html)
    parts.append(entries(cv.get("education"), H["education"],
                         lambda e: esc(e.get("degree")),
                         lambda e: esc(", ".join(x for x in (e.get("school"), e.get("location")) if x))))
    certs = cv.get("certifications") or []
    if certs:
        parts.append(f'<h2>{H["certifications"]}</h2><ul>' + "".join(
            f"<li>{esc(x.get('name'))}{' — ' + esc(x.get('issuer')) if x.get('issuer') else ''}"
            f"{' (' + fmt_date(x.get('date'), style, lang) + ')' if x.get('date') else ''}</li>" for x in certs) + "</ul>")
    if not tabular:
        parts.append(personal_block(cv, style, lang, H))
    if style.get("sign_off"):
        place = (c.get("location") or "").split(",")[0]
        today = dt.date.today().strftime("%d.%m.%Y")
        parts.append(f'<div class="signoff">{esc(place)}, {today}</div><div class="sigline">{esc(cv.get("name"))}</div>')
    styles = css(style, "cv")
    body = ""
    if theme != "default":
        styles += theme_css(theme) + country_lock_css(style)
        body = f' class="theme-{theme}{" layout-tabular" if tabular else ""}"'
    return (f'<!DOCTYPE html><html lang="{lang}"><head><meta charset="utf-8"><title>{esc(cv.get("name"))} — CV</title>'
            f"<style>{styles}</style></head><body{body}>{''.join(p for p in parts if p)}</body></html>")


# ── cover letter HTML ────────────────────────────────────────────────────
def cover_html(cover, cv, style):
    lang = cover.get("language") or cv.get("language") or "en"
    cs = style["cover"]
    to = cover.get("to") or {}
    c = cv.get("contact") or {}
    named = bool(to.get("name"))
    greeting = cover.get("greeting") or (pick(cs.get("greeting_named"), lang).format(name=to["name"]) if named
                                          else pick(cs.get("greeting"), lang))
    closing = cover.get("closing") or pick(cs.get("closing_named") if named and cs.get("closing_named")
                                           else cs.get("closing"), lang)
    date_txt = cover.get("date") or (dt.date.today().strftime("%d.%m.%Y") if cs["style"] == "din5008"
                                     else dt.date.today().strftime("%d %B %Y"))
    place = cover.get("place") or (c.get("location") or "").split(",")[0]
    sender = " · ".join(esc(x) for x in (cv.get("name"), c.get("location"), c.get("phone"), c.get("email")) if x)
    recipient = "<br>".join(esc(x) for x in [to.get("name"), to.get("company"), *(to.get("address") or [])] if x)
    paras = "".join(f"<p>{esc(p)}</p>" for p in cover.get("paragraphs", []))

    if cs["style"] == "din5008":
        subject = cover.get("subject") or f"{pick(cs.get('subject_prefix'), lang)} {cover.get('role', '')}".strip()
        body = (f'<div class="sender">{sender}</div><div class="recipient">{recipient}</div>'
                f'<div class="dateline right">{esc(place)}, {esc(date_txt)}</div>'
                f'<div class="subject">{esc(subject)}</div><p>{esc(greeting)}</p>{paras}'
                f'<div class="closing">{esc(closing)}</div><div class="signame">{esc(cv.get("name"))}</div>')
    else:
        head = (f"<h1 style='font-size:17pt'>{esc(cv.get('name'))}</h1>"
                f"<div class='contact'>{''.join(f'<span>{esc(c[k])}</span>' for k in ('location','phone','email','linkedin') if c.get(k))}</div>"
                f"<div class='rule'></div>")
        subject = cover.get("subject") or (f"Application for {cover['role']}" if cover.get("role") else "")
        body = (f"{head}<div class='dateline'>{esc(date_txt)}</div>"
                f"{'<div class=recipient style=min-height:0>' + recipient + '</div>' if recipient else ''}"
                f"{'<div class=subject>' + esc(subject) + '</div>' if subject else ''}"
                f"<p>{esc(greeting)}</p>{paras}<div class='closing'>{esc(closing)}</div>"
                f"<div style='margin-top:10mm'>{esc(cv.get('name'))}</div>")
    return (f'<!DOCTYPE html><html lang="{lang}"><head><meta charset="utf-8"><title>Cover letter</title>'
            f'<style>{css(style, "cover")}</style></head><body><div class="letter">{body}</div></body></html>')


# ── PDF engines ──────────────────────────────────────────────────────────
def find_chrome():
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "msedge", "chrome"):
        p = shutil.which(name)
        if p:
            return p
    for p in ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
              "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
              r"C:\Program Files\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"):
        if os.path.exists(p):
            return p
    return None


def to_pdf(html_path, pdf_path):
    url = "file://" + os.path.abspath(html_path)
    # 1. Playwright (most reliable headless print)
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            b = p.chromium.launch()
            pg = b.new_page()
            pg.goto(url)
            pg.pdf(path=pdf_path, prefer_css_page_size=True, print_background=True)
            b.close()
        return "playwright"
    except Exception:  # noqa: BLE001 — any failure means "try the next engine"
        pass
    # 2. Installed Chrome / Chromium / Edge
    chrome = find_chrome()
    if chrome:
        with tempfile.TemporaryDirectory() as prof:
            cmd = [chrome, "--headless=new", "--disable-gpu", "--no-sandbox", "--no-first-run",
                   "--disable-dev-shm-usage", "--disable-extensions", f"--user-data-dir={prof}",
                   "--no-pdf-header-footer", f"--print-to-pdf={pdf_path}", url]
            try:
                subprocess.run(cmd, capture_output=True, text=True, timeout=45)
            except subprocess.TimeoutExpired:
                pass
            if os.path.exists(pdf_path) and os.path.getsize(pdf_path) > 0:
                return "chrome"
    # 3. WeasyPrint
    try:
        from weasyprint import HTML
        HTML(filename=html_path).write_pdf(pdf_path)
        return "weasyprint"
    except Exception:  # noqa: BLE001
        pass
    # 4. wkhtmltopdf (old engine: layout is simpler, text stays ATS-readable)
    if shutil.which("wkhtmltopdf"):
        try:
            subprocess.run(["wkhtmltopdf", "--enable-local-file-access", "-q", html_path, pdf_path],
                           capture_output=True, timeout=90)
        except subprocess.TimeoutExpired:
            pass
        if os.path.exists(pdf_path) and os.path.getsize(pdf_path) > 0:
            return "wkhtmltopdf"
    return None


def pdf_text(pdf_path):
    try:
        from pypdf import PdfReader
        r = PdfReader(pdf_path)
        return "\n".join(p.extract_text() or "" for p in r.pages), len(r.pages)
    except Exception:  # noqa: BLE001
        pass
    if shutil.which("pdftotext"):
        out = subprocess.run(["pdftotext", "-layout", pdf_path, "-"], capture_output=True, text=True).stdout
        pages = out.count("\f") or 1
        return out, pages
    return None, None


# ── checks ───────────────────────────────────────────────────────────────
def numbers_in(text):
    return set(re.findall(r"\d[\d,.]*\s*(?:%|x|k|m|\+)?", text or "", re.I))


def flat_text(cv):
    return json.dumps({k: v for k, v in cv.items() if not k.startswith("_")}, ensure_ascii=False)


def check_facts(cv, master):
    """Tailored CV must not invent employers, titles, dates, numbers or skills."""
    warns = []
    mexp = {(e.get("company"), e.get("title"), e.get("start"), e.get("end")) for e in master.get("experience", [])}
    for e in cv.get("experience", []):
        key = (e.get("company"), e.get("title"), e.get("start"), e.get("end"))
        if key not in mexp:
            warns.append(f"experience entry differs from master: {e.get('title')} @ {e.get('company')} "
                         f"({e.get('start')}–{e.get('end')}) — titles, employers and dates must stay as in the resume")
    medu = {(e.get("degree"), e.get("school")) for e in master.get("education", [])}
    for e in cv.get("education", []):
        if (e.get("degree"), e.get("school")) not in medu:
            warns.append(f"education entry not in master: {e.get('degree')} — {e.get('school')}")
    master_text = flat_text(master)
    mnums = {n.replace(",", "").strip() for n in numbers_in(master_text)}
    claims = [cv.get("summary", "")]
    for e in cv.get("experience", []):
        claims += [e.get("about", "")] + list(e.get("bullets", []))
        claims += [b for g in e.get("groups") or [] for b in g.get("bullets", [])]
    claims += [b for p in cv.get("projects", []) for b in p.get("bullets", [])]
    for n in numbers_in(" ".join(c for c in claims if c)):
        if n.replace(",", "").strip() not in mnums:
            warns.append(f"number '{n.strip()}' is not in the master CV — invented metric?")
    lower = master_text.lower()
    for g in cv.get("skills", []):
        for s in g.get("items", []):
            if s.lower() not in lower:
                warns.append(f"skill '{s}' is not in the master CV — only list skills you have")
    return warns


def check_ats(pdf_path, cv, style, keywords):
    text, pages = pdf_text(pdf_path)
    if text is None:
        return ["couldn't read the PDF text to check it (install pypdf or poppler-utils)"], None
    warns = []
    low = text.lower()
    if len(text.strip()) < 200:
        warns.append("PDF has almost no extractable text — ATS can't read it")
    for must in (cv.get("name", ""), (cv.get("contact") or {}).get("email", "")):
        if must and must.lower() not in low.replace("\n", " "):
            warns.append(f"'{must}' not found in the PDF text")
    cover = None
    if keywords:
        hit = [k for k in keywords if k.lower() in low]
        cover = f"{len(hit)}/{len(keywords)} keywords found" + (
            f" · missing: {', '.join(k for k in keywords if k not in hit)}" if len(hit) < len(keywords) else "")
    return warns, (pages, cover)


# ── candidate years ──────────────────────────────────────────────────────
def years_from_experience(experience):
    """Years of experience from dated roles (overlaps counted once)."""
    months = set()
    today = dt.date.today()
    for e in experience or []:
        m = re.match(r"(\d{4})(?:-(\d{1,2}))?", str(e.get("start") or ""))
        if not m:
            continue
        s0 = int(m.group(1)) * 12 + int(m.group(2) or 1)
        end = str(e.get("end") or "present")
        m2 = re.match(r"(\d{4})(?:-(\d{1,2}))?", end)
        e0 = int(m2.group(1)) * 12 + int(m2.group(2) or 12) if m2 else today.year * 12 + today.month
        months.update(range(s0, e0 + 1))
    return round(max(len(months) - 1, 0) / 12, 1) if months else 0.0


def candidate_years(master):
    """prescore.my_years on data/resume.md when it exists, else from the master's dated roles."""
    resume = C.path("data", "resume.md")
    if os.path.exists(resume):
        try:
            import prescore
            return prescore.my_years(C.read_text("data/resume.md"))
        except Exception:  # noqa: BLE001
            pass
    if master and master.get("experience"):
        return years_from_experience(master["experience"])
    return None


# ── main ─────────────────────────────────────────────────────────────────
def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")[:40] or "x"


def build(kind, data, cv, style, out_dir, base_name, theme="default"):
    os.makedirs(out_dir, exist_ok=True)
    doc = cv_html(data, style, theme) if kind == "cv" else cover_html(data, cv, style)
    html_path = os.path.join(out_dir, f"{base_name}.html")
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(doc)
    pdf_path = os.path.join(out_dir, f"{base_name}.pdf")
    engine = to_pdf(html_path, pdf_path)
    return html_path, (pdf_path if engine else None), engine


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cv", required=True, help="CV JSON (tailored copy or master)")
    ap.add_argument("--cover", help="cover-letter JSON")
    ap.add_argument("--country", required=True, help="country style: germany, uk, usa, singapore, uae, india, …")
    ap.add_argument("--company", default="", help="used in the file name")
    ap.add_argument("--role", default="", help="job title (used to keep file names of different jobs apart)")
    ap.add_argument("--url", default="", help="job url (same url = same job: its file is overwritten, others are not)")
    ap.add_argument("--master", default=C.path("data", "cv.json"), help="master CV for the facts check")
    ap.add_argument("--keywords", default="", help="comma-separated job keywords to check coverage")
    ap.add_argument("--out", default=C.path("output"))
    ap.add_argument("--keep-html", action="store_true")
    ap.add_argument("--strict", action="store_true", help="exit 2 when any quality check is an error")
    ap.add_argument("--theme", choices=THEMES, default=None,
                    help="CV design (default: config/profile.yml cv_theme, else 'default'); country rules still win")
    a = ap.parse_args()
    theme = resolve_theme(a.theme)

    with open(a.cv, encoding="utf-8") as f:
        cv = json.load(f)
    style = load_style(a.country.lower())
    company = a.company or (json.load(open(a.cover, encoding="utf-8")).get("to", {}).get("company", "") if a.cover else "")
    person = FN.person_name(cv)
    role = a.role or (json.load(open(a.cover, encoding="utf-8")).get("role", "") if a.cover else "")
    key = FN.job_key(a.url, company, role)
    tag = FN.pick_tag(a.out, person, company, key, role)
    cv_base = FN.download_name(person, company, "cv", ext="", tag=tag)
    cover_base = FN.download_name(person, company, "cover", ext="", tag=tag)
    FN.register(a.out, cv_base, key)
    master = None
    if os.path.exists(a.master):
        with open(a.master, encoding="utf-8") as f:
            master = json.load(f)
    years = candidate_years(master)
    print(f"Style: {style['label']} · {style['paper']} · max {Q.target_pages(style, years)} page(s) "
          f"({'unknown' if years is None else f'{years:g}'} yrs experience) · photo: {style['photo']} · layout: {style['layout']} · theme: {theme}")
    for n in style.get("notes", []):
        print(f"  • {n}")

    warnings = []
    if master is not None and os.path.abspath(a.master) != os.path.abspath(a.cv):
        warnings += check_facts(cv, master)
    elif master is None:
        print("ℹ️  No master data/cv.json yet — facts check skipped.")

    pages_found = None
    html_path, pdf_path, engine = build("cv", cv, cv, style, a.out, cv_base, theme)
    outputs = []
    if pdf_path:
        w, info = check_ats(pdf_path, cv, style, [k.strip() for k in a.keywords.split(",") if k.strip()])
        warnings += w
        pages, cov = info or (None, None)
        pages_found = pages
        outputs.append(f"CV  → {os.path.relpath(pdf_path, C.ROOT)} ({pages} page(s), engine: {engine})"
                       + (f" · {cov}" if cov else ""))
        if not a.keep_html:
            os.remove(html_path)
    else:
        outputs.append(f"CV  → {os.path.relpath(html_path, C.ROOT)} (no PDF engine found — open it and Print → Save as PDF)")

    if a.cover:
        with open(a.cover, encoding="utf-8") as f:
            cover = json.load(f)
        h2, p2, e2 = build("cover", cover, cv, style, a.out, cover_base)
        if p2:
            _, pages2 = pdf_text(p2)
            if pages2 and pages2 > 1:
                warnings.append(f"cover letter is {pages2} pages — keep it to 1")
            outputs.append(f"Cover letter → {os.path.relpath(p2, C.ROOT)} (engine: {e2})")
            if not a.keep_html:
                os.remove(h2)
        else:
            outputs.append(f"Cover letter → {os.path.relpath(h2, C.ROOT)} (HTML — print to PDF)")

    print("\n".join(outputs))
    quality = Q.check_quality(cv, style, years, pages_found, master_text=flat_text(master) if master else "")
    print("\n" + Q.format_block(quality))
    if warnings:
        print("\nCheck before sending:")
        for w in warnings:
            print(f"  ⚠️  {w}")
    else:
        print("\nChecks passed ✅")
    if a.strict and any(i["level"] == "error" for i in quality):
        print("\n--strict: quality errors found — fix them before using this CV.")
        sys.exit(2)


if __name__ == "__main__":
    main()
