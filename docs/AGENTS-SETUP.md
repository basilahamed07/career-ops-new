# Run the kit in any AI agent

The kit is **plain files**: Markdown instructions + small Python scripts (standard library only).
Any agent that can read files can follow it. A terminal unlocks the scripts; the Apify connector (MCP) unlocks
job-board scraping.

## What each agent reads automatically

| Agent | Reads | Already in the kit |
|---|---|---|
| Claude Code (local or cloud) | `CLAUDE.md` → `AGENTS.md`, skill in `.claude/skills/`, MCP in `.mcp.json` | ✅ |
| OpenAI Codex (CLI / IDE / cloud) | `AGENTS.md`, skills in `.agents/skills/` | ✅ |
| Gemini CLI | `GEMINI.md` (imports `AGENTS.md`) | ✅ |
| Cursor | `.cursor/rules/job-finder.mdc`, also `AGENTS.md` | ✅ |
| GitHub Copilot (VS Code / cloud agent) | `.github/copilot-instructions.md` | ✅ |
| Windsurf | `.windsurfrules` | ✅ |
| OpenCode, Amp, Zed, others | `AGENTS.md` (the shared standard) | ✅ |
| Claude chat / ChatGPT / Gemini app | paste `dist/<country>-prompt.md` or save `dist/SKILL.md` as a Claude skill | ✅ |

Then just say: **"Run the daily search for UAE"**, **"Check this job: <url>"**, **"Tailor my CV for #3"**,
**"What follow-ups are due?"**

## Three ways to get jobs (pick what your agent has)

| Has… | Job boards (LinkedIn, Naukri, Bayt…) | Company career pages | Cost |
|---|---|---|---|
| Apify MCP connector | ✅ via `call-actor` | ✅ via `scan_careers.py` or web | Apify credit (capped) |
| Terminal + `APIFY_TOKEN` | ✅ `scripts/run_apify.py` | ✅ `scripts/scan_careers.py` | Apify credit (capped) |
| Web search only | ⚠️ `web_search_fallback` queries (slower, less complete) | ✅ open the careers URLs | free |

## Add the Apify connector (MCP) to your agent

Get a token at console.apify.com → Settings → API & Integrations. Keep it out of the repo
(environment variable / secret store).

- **Claude Code:** `.mcp.json` is included — set `APIFY_TOKEN` in your shell. On claude.ai, connect Apify under
  Settings → Connectors instead (works in cloud sessions and scheduled tasks with no network changes).
- **Codex CLI** — `~/.codex/config.toml`:
  ```toml
  [mcp_servers.apify]
  command = "npx"
  args = ["-y", "@apify/actors-mcp-server"]
  env = { APIFY_TOKEN = "your-token" }
  ```
- **Gemini CLI** — `.gemini/settings.json`:
  ```json
  { "mcpServers": { "apify": { "command": "npx", "args": ["-y", "@apify/actors-mcp-server"],
      "env": { "APIFY_TOKEN": "$APIFY_TOKEN" } } } }
  ```
- **Cursor** — `.cursor/mcp.json`: same shape as Gemini's `mcpServers` block.
- **VS Code / Copilot** — `.vscode/mcp.json`:
  ```json
  { "servers": { "apify": { "type": "stdio", "command": "npx", "args": ["-y", "@apify/actors-mcp-server"],
      "env": { "APIFY_TOKEN": "${env:APIFY_TOKEN}" } } } }
  ```

MCP config formats change between versions — if one doesn't load, check that agent's MCP docs.
Without MCP, the terminal script `scripts/run_apify.py` does the same job with `APIFY_TOKEN` set.

## What the scripts need

| Script | Needs | Network domains it calls |
|---|---|---|
| `run_apify.py` | Python 3.9+, `APIFY_TOKEN` | api.apify.com |
| `scan_careers.py` | Python 3.9+ | boards-api.greenhouse.io, api.lever.co, api.eu.lever.co, api.ashbyhq.com, *.myworkdayjobs.com, *.myworkdaysite.com, api.smartrecruiters.com, apply.workable.com, *.recruitee.com, *.teamtailor.com, *.jobs.personio.de, *.jobs.personio.com, *.bamboohr.com |
| `scan_careers.py` (extra systems) | Python 3.9+ | *.breezy.hr, *.pinpointhq.com, api.rippling.com, api.gem.com, *.eightfold.ai, *.oraclecloud.com, *.freshteam.com, careers.jobscore.com, *.applytojob.com, jobs.jobvite.com, and any careers site you list (generic reader) |
| `scan_boards.py` | Python 3.9+ | remoteok.com, remotive.com, www.arbeitnow.com, himalayas.app, jobicy.com, weworkremotely.com, hn.algolia.com |
| `job_signals.py` | Python 3.9+ | none |
| `tracker.py` | Python 3.9+ | none |
| `discover_companies.py` | Python 3.9+, `APIFY_TOKEN` | api.apify.com |
| `sponsor_check.py` | Python 3.9+ | www.gov.uk, assets.publishing.service.gov.uk |
| `check_liveness.py` | Python 3.9+ | the job's own site |
| `make_pdf.py` | Python 3.9+ and **one** of: Playwright (`pip install playwright && playwright install chromium`), Chrome/Chromium/Edge, WeasyPrint, wkhtmltopdf | none |
| `tracker.py`, `build_bundle.py` | Python 3.9+ | none |

**Claude Code cloud / Codex cloud:** their default network allows only common developer sites. Add the domains
above to the environment's allowed list (Claude: Cloud environment → Network access → Custom), or use the
Apify connector, which needs no network change.

## Why career-ops needs Node + a terminal (and this kit mostly doesn't)

career-ops is a **program**: ~300 Node.js scripts (164 job-site scanners, a Playwright PDF renderer, a Go
dashboard, tracker tools). The AI calls those scripts, so it needs Node 22, Playwright's browser and a terminal
on your machine.

This kit puts the **logic in Markdown** (which any AI can follow, even in a plain chat) and keeps the scripts
small, optional and dependency-free (Python standard library). With a terminal you get speed and the PDF
builder; without one, the agent does the same steps by hand.
