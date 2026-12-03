#!/usr/bin/env python3
"""
build_bundle.py — glue the kit into single-file prompts for places that can't read folders.

    python scripts/build_bundle.py

Creates:
    dist/singapore-prompt.md, dist/india-prompt.md, dist/uae-prompt.md, ...  (one per country file)
    dist/SKILL.md   (all countries in one Claude skill)

Run it again after you edit any file, so the bundles stay in sync.
"""
import glob
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CORE = [
    "AGENTS.md",
    "modes/_shared.md",
    "modes/daily-search.md",
    "modes/evaluate-one.md",
    "modes/tailor-cv.md",
    "modes/followup.md",
    "modes/interview-prep.md",
    "modes/outreach.md",
    "modes/find-careers.md",
    "modes/add-country.md",
    "modes/unattended.md",
    "templates/daily-report.md",
    "templates/job-card.md",
    "providers/README.md",
    "config/companies.md",
    "templates/cv/country-styles.json",
]

HEADER = """> **Single-file edition.** Every `path/file.md` mentioned below is a section of this
> document headed `FILE: path/file.md`. For `data/resume.md` use the resume attached in chat.
> For `data/tracker.md` / `data/blacklist.md`: use them if this tool can read the user's files or
> project knowledge; otherwise ask the user to paste them, and print new tracker rows at the end.
"""


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read().strip()


def section(rel):
    return f"\n\n---\n\n# FILE: {rel}\n\n{read(rel)}"


def sources_of(country_rel):
    m = re.search(r"```json\s*(\{.*?\})\s*```", read(country_rel), re.S)
    return json.loads(m.group(1))["sources"] if m else []


def bundle(countries):
    provider_ids = []
    for c in countries:
        for s in sources_of(c):
            if s not in provider_ids:
                provider_ids.append(s)
    parts = [HEADER]
    parts += [section(r) for r in CORE]
    parts.append(section("config/profile.example.yml"))   # never bundle the private profile
    parts += [section(c) for c in countries]
    if len(countries) == 1:
        comp = 'companies/' + os.path.basename(countries[0])
        if os.path.exists(os.path.join(ROOT, comp)):
            parts.append(section(comp))
    parts += [section(f"providers/{p}.md") for p in provider_ids]
    return "".join(parts).strip() + "\n"


def main():
    out = os.path.join(ROOT, "dist")
    os.makedirs(out, exist_ok=True)
    countries = sorted(
        os.path.relpath(p, ROOT)
        for p in glob.glob(os.path.join(ROOT, "countries", "*.md"))
        if not os.path.basename(p).startswith("_")
    )
    for c in countries:
        name = os.path.splitext(os.path.basename(c))[0]
        title = f"# JOB FINDER — {name.upper()} (single-file prompt)\n\n"
        with open(os.path.join(out, f"{name}-prompt.md"), "w", encoding="utf-8") as f:
            f.write(title + bundle([c]))
        print("wrote", f"dist/{name}-prompt.md")

    names = ", ".join((lambda n: n.upper() if len(n) <= 3 else n.title())(os.path.splitext(os.path.basename(c))[0]) for c in countries)
    front = (
        "---\n"
        "name: job-finder\n"
        f"description: Overseas job search ({names}) from the attached resume - job boards via Apify + company "
        "career pages, visa/sponsorship checks, 1-5 scores, deep job check, country-styled CV and cover letter, "
        "follow-ups.\n"
        "---\n\n# JOB FINDER (all countries)\n\n"
    )
    with open(os.path.join(out, "SKILL.md"), "w", encoding="utf-8") as f:
        f.write(front + bundle(countries))
    print("wrote dist/SKILL.md")


if __name__ == "__main__":
    main()
