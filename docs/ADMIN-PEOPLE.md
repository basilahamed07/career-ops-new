# Admin: the People page

Only admins see this page. Open the website, sign in, then go to **People** (`/people`).

## Add a new user
1. Type a short name (lowercase letters, digits, `-` or `_`, starting with a letter) and a password.
2. Pick **user** or **admin**.
3. Upload the person's resume (PDF, DOCX, TXT or MD, up to 5 MB). Scanned PDFs (pictures of text) do not work:
   upload a DOCX or TXT instead.
4. Choose which AI reads it (optional) and click **Add**.
5. Watch the steps. At the end the person can sign in with the name and password you typed.

The new person gets their own folder, `~/job-finder-<name>`, a lean copy of the kit (about 16 MB). Nothing
personal from you is copied (no resume, no CV, no tracker rows, no profile).

**Shared logins warning.** The box "Share my AI and Apify logins" is ticked by default. It copies your `.env`
(your AI and Apify keys) into the new person's folder, so their searches use YOUR accounts and limits. Untick it
to give them an empty `.env`; then you must add their keys yourself. The keys are never shown on the page or in logs.

## Update a person's resume by upload
Open the person (click their name), choose a new resume file and click **Upload**. The AI rebuilds their CV data
and updates a few profile fields from it. Nothing changes yet: you get a **review** panel.

## Update a person's resume by chat
Open the person and type what to change ("add that she now leads a team of 5"). The AI only uses facts from your
message and the current resume. It never invents dates, employers, numbers or skills. You get the same review panel.

## Accept, discard and undo
- The review shows what changed, new or removed skills, profile fields before and after, and warnings (for
  example a number that appears in neither the old resume nor your message).
- **Accept**: first a dated backup is saved in `<their folder>/data/backups/`, then the files are replaced.
- **Discard**: the AI's copies are deleted. Nothing changed.
- **Undo** after Accept: in the person's Backups list click **Restore** on the backup. The current files are
  backed up first, so you can undo the undo. Stored resume backups and uploaded resume copies are kept for **7 days**
  (`resume_retention_days`, up to `backups_keep` versions) and older ones are removed automatically.

Only one job runs at a time on the whole website, and each person can have only one waiting review.
Restarting or updating the website waits for a running job.

## Daily search (run from the website, admin only)
The automatic daily timer runs only for the main folder (`~job-finder`). To run a specific person's search from
the website, open their page (`/people/<name>`, visible only to admins) and click **Run daily search now**
(or **Rebuild their website** / **Today's run log**). You can also run `bash ~/job-finder-<name>/scripts/run_daily.sh`
in a terminal.

## Settings: `config/admin.json`
Defaults are in `config/admin.json`. To change them on one server, put only the keys you want in
`config/admin.local.json` (not tracked). Main keys: `upload_max_bytes`, `allowed_types`, `resume_text_min_chars`,
`resume_text_max_chars`, `password_min_length`, `kits_root`, `kit_prefix`, `copy_env_default`, `backups_keep`,
`resume_retention_days`, `ai_timeout_secs`, `chat_max_chars`, `min_free_disk_mb`.

## If something fails
A failed add removes the half-made folder (never an existing one) and creates no login. A failed update is
discarded and nothing changes. The red message says why; the steps list shows where it stopped.

## Choosing a country when you add someone
- The **Add a person** form has a country list. It is built from the files in `countries/`, so a new `countries/<name>.md` shows up by itself.
- Their **search country** decides the job sites, the CV style, the visa rules and the sponsorship checks for that country.
- Tick **They need a visa or work permit there** (on by default) when they must be sponsored. The kit then drops posts that refuse sponsorship.
  Untick it when they can already work there; the sponsorship filter is switched off for them.
- What is set in their folder: `default_country` and the sponsorship and work-authorisation lines in `config/profile.yml`, and `JOB_COUNTRIES` in `.env`.
  The AI that reads the resume cannot change the country afterwards. To change it later, edit those lines or ask the AI in the chat on their page.
- Their daily search still has to be started by hand (see above): `bash ~/job-finder-<name>/scripts/run_daily.sh`.
- First version: one country per person.

