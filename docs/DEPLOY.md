# Deploy — run the daily job on a schedule and see results on a website

Two ways. **A (your own server) is recommended.** B is a backup if you don't want a server.

```
            07:00 weekdays (systemd timer)
                     │
              scripts/run_daily.sh
   ┌─────────────────┼──────────────────────┐
   1. PYTHON collects   2. CLAUDE (headless)    3. PYTHON builds site
   careers · boards ·   scores, writes           scripts/build_site.py
   Apify (if token)     reports/daily/*.md,      → /var/www/jobs
                        updates tracker                │
                                                nginx: HTTPS + password
                                                       │
                                            you: https://<server-ip>/
```
If step 2 fails, steps 1 and 3 still run, and the **Status** page shows what broke.

---

## A. Your own AWS server (Ubuntu 22.04, t3.medium)

### A1. AWS console (once)
1. **Start the instance** (it is stopped now). The Elastic IP keeps the same address after a stop/start.
2. **Security group → inbound rules**
   - `22` (SSH): source = **My IP** only.
   - `443` (HTTPS): your IP only if it never changes, otherwise anywhere (the password protects it).
   - `80`: optional; only redirects to 443.
3. **Instance → Actions → Instance settings → Modify instance metadata options → IMDSv2 = Required** (AWS recommends it).
4. Cost notes (check your Billing page, prices change): the instance bills while running; AWS also charges for public IPv4 addresses.
   T3 "unlimited" can add CPU-credit charges if CPU stays high — this job is light. Keep the server on at first; once it works you can
   consider stopping it outside the run window (the website is then offline while it is stopped).

### A2. Copy the kit to the server (from your computer)
```
chmod 400 "your-key.pem"
scp -i "your-key.pem" job-finder.zip ubuntu@<your-server-ip>:~
ssh -i "your-key.pem" ubuntu@<your-server-ip>
# on the server:
sudo apt-get install -y unzip && unzip job-finder.zip && cd job-finder
```
Never paste the `.pem` file, your Apify token or Claude token into any chat.

### A3. Setup script (on the server)
```
bash deploy/setup-ubuntu.sh
```
It asks before each step: packages → Node 20 → Claude Code → nginx with HTTPS and a password → `.env` → daily timer.

### A4. Log Claude Code in (on the server)
- Subscription: `claude setup-token`, then put the token in `.env` as `CLAUDE_CODE_OAUTH_TOKEN`.
- Or an API key: put it in `.env` as `ANTHROPIC_API_KEY` (pay per use).
- Check the current login options with `claude --help` — they change.
- Test: `claude -p "say hello"` should answer.

### A5. Fill your data, then test once by hand
```
nano data/resume.md        # paste your resume
nano .env                  # APIFY_TOKEN, JOB_COUNTRIES, tokens
bash scripts/run_daily.sh  # whole flow, ~2–5 minutes
```
Open `https://<your-server-ip>/` → accept the one-time certificate warning → log in.

### A6. Daily use
- Timer status: `systemctl list-timers kit-daily.timer`
- Logs: `journalctl -u kit-daily -n 80` or `logs/<date>.log`
- Run now: `sudo systemctl start kit-daily`
- Change the time: edit `/etc/systemd/system/kit-daily.timer` → `sudo systemctl daemon-reload && sudo systemctl restart kit-daily.timer`
- **Clean padlock (no warning):** point a domain (or a free dynamic-DNS name) at the IP, then
  `sudo apt-get install -y certbot python3-certbot-nginx && sudo certbot --nginx -d your.name`.

### A7. Safety rules built in
- Claude can only run `python3 scripts/…`, read files in the kit, and write reports/tracker (`.claude/settings.json`). It cannot read `.env`, use curl/ssh/rm/sudo, or push to git.
- The agent never applies to jobs or sends messages (AGENTS.md hard rules).
- The site is HTTPS + password, `noindex`, and rate-limited. Keep `.env` at `chmod 600`.

---

## B. Claude Code in the cloud (no server)

1. Put the kit in a **private** GitHub repo (it contains your resume and tracker).
2. In your cloud environment: **custom network access** and add the domains in `docs/AGENTS-SETUP.md` (ATS, job boards, api.apify.com).
   The default network blocks most of them, so scanners fail without this.
3. Add `APIFY_TOKEN` as a secret.
4. Create a routine (scheduled task), weekdays, with this prompt:
   > Run `bash scripts/run_daily.sh` with `SKIP_CLAUDE=1`, then follow `modes/unattended.md` for country singapore.
   > Then run `python3 scripts/build_site.py --out site`. Commit `data/tracker.md`, `data/tracker-history.jsonl`, `reports/daily/` and `site/`.
5. **Show the website:** connect the repo to a static host (Cloudflare Pages, Netlify) and publish the `site/` folder.
   Cloud runs commit to a `claude/…` branch, so either merge it daily or point the host at that branch.
6. **Why B is weaker:** every run starts from a fresh clone, so the tracker only survives if it is committed back; and the host is a separate step.
   Test B once by hand before trusting it.

Use A as the main system. B is a spare.
