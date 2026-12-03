#!/usr/bin/env python3
"""
job_signals.py — 22 visa/legal/legitimacy signals for ONE job, read from the job text.
Used by modes/evaluate-one.md (section "Legal & legitimacy signals"). Pure text rules, no network.

    python scripts/job_signals.py --file jd.txt --country germany --posted 2026-10-01 --years 3
    cat jd.txt | python scripts/job_signals.py --json
    python scripts/job_signals.py --run data/runs/2026-11-17-uae.json      # batch: one line per job

Each signal: id, group (visa | legitimacy | terms), level (block | warn | info | good), note, evidence.
Verdicts: visa  = BLOCKED / UNCLEAR / POSITIVE   ·   legitimacy = SUSPICIOUS / CAUTION / OK
Signals are hints from wording, not proof: the final call stays with the person (and the evaluation).
"""
import argparse
import datetime as dt
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

# (id, group, level, note, regex)
RULES = [
    # — visa / work authorisation —
    ("citizens_only", "visa", "block", "Citizens / permanent residents only",
     r"\b(u\.?s\.?\s*citizens?\s*(only|required)|citizens?\s+only|must\s+be\s+a\s+(u\.?s\.?\s*)?citizen|"
     r"permanent\s+residents?\s+only|green\s*card\s+holders?\s+only|nationals?\s+only)\b"),
    ("no_sponsorship", "visa", "block", "Employer says it will NOT sponsor a visa",
     r"(no|not|unable\s+to|cannot|can't|won't|will\s+not|does\s+not|do\s+not)\s+(provide\s+|offer\s+)?"
     r"(visa\s+)?sponsor(ship)?|without\s+(the\s+need\s+for\s+)?(visa\s+)?sponsorship|"
     r"not\s+(able|eligible)\s+to\s+sponsor|sponsorship\s+is\s+not\s+(available|offered|provided)"),
    ("work_auth_required", "visa", "warn", "Must already have the right to work there",
     r"(must|need to|should)\s+(already\s+)?(have|hold|possess)\s+(valid\s+)?(the\s+)?(legal\s+)?"
     r"(right|authori[sz]ation|permit|eligibility)\s+to\s+work|"
     r"(legally|currently)\s+(authori[sz]ed|eligible|entitled)\s+to\s+work|existing\s+work\s+(permit|visa)"),
    ("clearance", "visa", "block", "Security clearance required (needs citizenship)",
     r"\b(security\s+clearance|ts/sci|top\s+secret|secret\s+clearance|dv\s+clearance|sc\s+clearance|"
     r"baseline\s+personnel\s+security|bpss)\b"),
    ("export_control", "visa", "warn", "Export-control / ITAR / defence work (often citizens or PR only)",
     r"\b(itar|ear\s+controlled|export[- ]controlled|u\.s\.\s*person|defen[cs]e\s+contractor)\b"),
    ("residency_required", "visa", "warn", "Must already live in the country / region",
     r"(must|need to|should)\s+(currently\s+)?(reside|live|be\s+based|be\s+located)\s+(in|within)|"
     r"(local|resident)\s+candidates?\s+only|applicants?\s+must\s+be\s+(located|based)"),
    ("local_language", "visa", "warn", "Local language required (check your level)",
     r"\b(fluent|native|business[- ]level|proficient|c1|c2)\b[^.]{0,40}\b(german|french|dutch|japanese|arabic|"
     r"spanish|italian|swedish|polish|portuguese|mandarin|korean)\b|"
     r"\b(german|french|dutch|japanese|arabic|spanish|italian|swedish|polish|portuguese|mandarin|korean)\b"
     r"[^.]{0,30}\b(fluent|native|required|mandatory|c1|c2)\b"),
    ("sponsorship_offered", "visa", "good", "Visa sponsorship / relocation offered",
     r"(visa|work\s+permit)\s+sponsorship\s+(is\s+)?(available|provided|offered|supported)|"
     r"we\s+(can|will|do)\s+sponsor|sponsor(ship)?\s+(available|provided)|relocation\s+(support|package|assistance|"
     r"bonus|allowance)|we\s+(help|support|assist)\s+with\s+(your\s+)?(visa|relocation|work\s+permit)"),
    ("visa_route_named", "visa", "good", "Names a real skilled-worker route",
     r"\b(blue\s+card|skilled\s+worker\s+visa|employment\s+pass|s\s*pass|golden\s+visa|h-?1b|tn\s+visa|"
     r"global\s+talent|highly\s+skilled\s+migrant|kennismigrant|opportunity\s+card|chancenkarte|"
     r"critical\s+skills|intra[- ]company\s+transfer|tech\.?pass)\b"),
    # — legitimacy / scam —
    ("pay_to_apply", "legitimacy", "block", "Asks the candidate to pay (fee, deposit, training, kit)",
     r"(registration|application|processing|training|security|joining|admin)\s+(fee|deposit|charges?)|"
     r"pay\s+(a\s+)?(fee|deposit)|refundable\s+(deposit|fee)|purchase\s+(your\s+own\s+)?(equipment|laptop|kit)"),
    ("chat_app_only", "legitimacy", "warn", "Contact only via WhatsApp / Telegram / Signal",
     r"\b(whats\s*app|telegram|signal\s+app|wechat|text\s+us\s+at)\b"),
    ("free_email", "legitimacy", "warn", "Recruiter uses a free email address (gmail, yahoo, outlook…)",
     r"[\w.+-]+@(gmail|yahoo|outlook|hotmail|aol|proton(mail)?|rediffmail)\.\w+"),
    ("too_good_pay", "legitimacy", "block", "Guaranteed / unrealistic earnings language",
     r"(earn|make)\s+(up\s+to\s+)?[$€£₹]?\s?\d[\d,]*\s*(/|per|a)\s*(day|hour|week)|guaranteed\s+(income|salary|"
     r"earnings)|no\s+experience\s+(needed|required)[^.]{0,60}(high|\$|€|£)|get\s+rich"),
    ("pressure", "legitimacy", "warn", "Pressure wording (urgent / apply now / limited seats)",
     r"\b(urgent(ly)?\s+hiring|immediate\s+(joiners?|start|hiring)|apply\s+now\s+before|limited\s+(seats|slots|"
     r"positions)|hurry|walk[- ]in\s+interview\s+today)\b"),
    ("thin_description", "legitimacy", "warn", "Very short / vague description",  # handled in code
     r"$^"),
    ("old_posting", "legitimacy", "warn", "Posted a long time ago (likely filled or ghost job)",  # code
     r"$^"),
    ("experience_mismatch", "legitimacy", "warn", "Years asked far above your experience",  # code
     r"$^"),
    # — terms / conditions —
    ("no_salary", "terms", "info", "No salary stated (ask early; check local market)",  # code
     r"$^"),
    ("contract_only", "terms", "warn", "Contract / freelance / C2C — usually no visa sponsorship",
     r"\b(contract(or)?\s+(role|position|basis)|freelance|c2c|corp[- ]to[- ]corp|fixed[- ]term\s+contract|"
     r"1099|day\s+rate|inside\s+ir35|outside\s+ir35)\b"),
    ("unpaid_or_commission", "terms", "block", "Unpaid / internship-only / commission-only",
     r"\b(unpaid|commission[- ]only|volunteer|stipend\s+only|performance[- ]based\s+pay\s+only)\b"),
    ("service_bond", "terms", "warn", "Service bond / notice-period penalty / non-compete",
     r"\b(service\s+(bond|agreement)|bond\s+period|notice\s+period\s+buy[- ]?out|non[- ]compete|"
     r"liquidated\s+damages|minimum\s+(service|commitment)\s+of\s+\d+\s+(year|month))"),
    ("agency_post", "terms", "info", "Posted by an agency / 'our client' (real employer hidden)",
     r"\b(our\s+client|on\s+behalf\s+of\s+(a|our)|leading\s+(client|company)\s+in|confidential\s+(client|"
     r"company|employer)|staffing|recruitment\s+(agency|consultancy)|talent\s+partner)\b"),
]
assert len(RULES) == 22, len(RULES)

YEARS_RE = re.compile(r"(\d{1,2})\s*\+?\s*(?:-|to|–)?\s*(\d{1,2})?\s*\+?\s*(?:years|yrs)\b", re.I)


def _evidence(text, m):
    s = max(0, m.start() - 40)
    return " ".join(text[s:m.end() + 40].split())


def analyse(text, posted=None, salary="", years=None, today=None):
    """Return {signals: [...], visa: verdict, legitimacy: verdict, years_asked: n|None}."""
    today = today or dt.date.today()
    text = text or ""
    out = []
    for sid, group, level, note, rx in RULES:
        if rx == r"$^":
            continue
        m = re.search(rx, text, re.I)
        if m:
            out.append({"id": sid, "group": group, "level": level, "note": note, "evidence": _evidence(text, m)})

    def add(sid, group, level, note, ev=""):
        out.append({"id": sid, "group": group, "level": level, "note": note, "evidence": ev})

    if len(text.split()) < 80:
        add("thin_description", "legitimacy", "warn", "Very short / vague description",
            f"{len(text.split())} words")
    d = C.parse_date(posted) if posted else None
    if d and (today - d).days > 45:
        add("old_posting", "legitimacy", "warn", "Posted a long time ago (likely filled or ghost job)",
            f"{(today - d).days} days old")
    asked = None
    nums = []
    for m in YEARS_RE.finditer(text):
        lo = int(m.group(1))
        if lo <= 30:
            nums.append(lo)
    if nums:
        asked = max(nums)
    if asked is not None and years is not None and asked >= years + 3:
        add("experience_mismatch", "legitimacy", "warn", "Years asked far above your experience",
            f"asks {asked}+ years, you have ~{years}")
    if not salary and not re.search(r"[$€£₹]\s?\d|\b\d[\d,.]*\s?(k|lpa|lakhs?|aed|sgd|eur|usd|gbp|chf)\b", text, re.I):
        add("no_salary", "terms", "info", "No salary stated (ask early; check local market)")

    ids = {s["id"] for s in out}
    blocked_visa = {"citizens_only", "no_sponsorship", "clearance"} & ids
    if blocked_visa and "sponsorship_offered" not in ids:
        visa = "BLOCKED"
    elif {"sponsorship_offered", "visa_route_named"} & ids and not blocked_visa:
        visa = "POSITIVE"
    else:
        visa = "UNCLEAR"
    bad = [s for s in out if s["group"] == "legitimacy" and s["level"] == "block"]
    warns = [s for s in out if s["group"] == "legitimacy" and s["level"] == "warn"]
    legit = "SUSPICIOUS" if bad or len(warns) >= 3 else "CAUTION" if warns else "OK"
    return {"signals": out, "visa": visa, "legitimacy": legit, "years_asked": asked}


ICON = {"block": "🔴", "warn": "🟡", "info": "⚪", "good": "🟢"}


def render(res):
    lines = [f"Visa signal: **{res['visa']}** · Legitimacy: **{res['legitimacy']}**", ""]
    if not res["signals"]:
        lines.append("No signals found in the text.")
    else:
        lines += ["| | Signal | Group | Evidence |", "|---|---|---|---|"]
        order = {"block": 0, "warn": 1, "good": 2, "info": 3}
        for s in sorted(res["signals"], key=lambda s: order[s["level"]]):
            lines.append(f"| {ICON[s['level']]} | {s['note']} | {s['group']} | {s['evidence'][:110]} |")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", help="job text file (default: read stdin)")
    ap.add_argument("--run", help="a data/runs/*.json file: check every job")
    ap.add_argument("--posted", default="")
    ap.add_argument("--salary", default="")
    ap.add_argument("--years", type=float, help="your years of experience (default: candidate.years_experience in config/profile.yml)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    years = a.years
    if years is None:
        v = C.profile_value("candidate.years_experience")
        years = float(v) if v and str(v).replace(".", "").isdigit() else None
    if a.run:
        jobs = json.load(open(a.run, encoding="utf-8")).get("jobs", [])
        for j in jobs:
            r = analyse(j.get("description", ""), j.get("posted_at"), j.get("salary_text", ""), years)
            flags = ",".join(s["id"] for s in r["signals"] if s["level"] in ("block", "warn"))
            print(f"{r['visa']:<8} {r['legitimacy']:<10} {j.get('company', '')[:22]:<22} {j.get('title', '')[:38]:<38} {flags}")
        return
    text = open(a.file, encoding="utf-8").read() if a.file else sys.stdin.read()
    r = analyse(text, a.posted, a.salary, years)
    print(json.dumps(r, indent=2, ensure_ascii=False) if a.json else render(r))


if __name__ == "__main__":
    main()
