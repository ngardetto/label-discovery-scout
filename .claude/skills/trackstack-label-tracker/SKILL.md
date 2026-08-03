---
name: Trackstack Label Tracker
description: Weekly discovery of new Trackstack label/artist submission links (tstack.app/<handle>), found via relation-search from a seed list plus a persistent candidate-recheck queue, logged to a Google Sheet, with a Gmail summary sent each run. Submission (attaching a track and sending) only happens in a live, logged-in session on explicit user request — never on the unattended cron run. Use for the weekly label-discovery run, checking candidate status, or any request about tracking/submitting to music labels on Trackstack.
metadata:
  version: "2.2.0"
---

# Trackstack Label Tracker

See memory files `project-label-discovery`, `user-profile`, `reference-trackstack`.

## Config
`config.json` holds the Google Sheet id, seed labels, discovery genres, per-tab column schemas, the notify email, per-run search budget, and the sender profile. Key fields:

- `sender.email` — the user's email (used to look up their Trackstack account on every submission)
- `sender.instagram_handle` — optional, e.g. `"yourhandle"` (no `@`, no URL). Required by some labels.
- `sender.spotify_artist_url` — optional, full Spotify artist URL, e.g. `"https://open.spotify.com/artist/..."`.
- `notify_email` — where the weekly Gmail summary goes.
- `search_budget_per_run` — max web_searches and browser_loads per discovery run.
- `candidate_recheck_days` — how many days before re-checking an unresolved candidate.

## Repository (Google Sheet) — 3 tabs
Tracker: see `sheet_url` in config.json.

- **Labels** — confirmed, currently-open Trackstack links. Columns: Label Name | Trackstack Link | Genre/Style | Date Discovered | Source (seed/discovered) | Notes.
- **Candidates** — relation-search pipeline, labels/artists found via searching "similar to <seed>" that don't have a confirmed link yet (or didn't last time). Columns: Name | Type (label/artist) | Related To (seed) | Trackstack Link | Status | Last Checked | Notes. `Status` is one of: `no link found`, `link found` (promote to Labels), `dropped`.
- **Submissions** — one row per actual send event (supports multiple submissions to the same label over time). Columns: Label Name | Track Submitted (file name) | Date Submitted | Status | Notes.

Sheet helper (`sheet.py`) takes a tab name as the first argument. Always run with the absolute env path:
```bash
cd /workspace/.claude/skills/trackstack-label-tracker
uv run --env-file /workspace/.env --with requests --with python-dotenv sheet.py read Labels
uv run --env-file /workspace/.env --with requests --with python-dotenv sheet.py find Candidates "Some Label"
uv run --env-file /workspace/.env --with requests --with python-dotenv sheet.py append Labels '[[ "Label","https://tstack.app/label","genre","2026-07-21","discovered","notes" ]]'
uv run --env-file /workspace/.env --with requests --with python-dotenv sheet.py update_row Candidates 4 '[ ...full row... ]'
uv run --env-file /workspace/.env --with requests --with python-dotenv sheet.py ensure_tab Candidates
```
`find()` and `update_row()` both use 1-indexed sheet row numbers (row 1 = header) — the row number `find()` returns is directly usable in `update_row()`. `read()`/`find()` pad rows to the tab's full column width, so short rows from the Sheets API (trailing blanks trimmed) never cause an index error.

## Weekly workflow (discovery-only — no submission attempt)
0. **Broad sweep first: web search `"tstack.app"`** (plus genre keywords, e.g. `"tstack.app" house`). This surfaces indexed label inbox pages directly — a known shortcut in the scene for finding the current list of labels accepting submissions — and is cheaper/wider than one-by-one relation-search or slug-guessing. Run this before the per-seed relation-search below, log any new confirmed handles straight to Labels/Candidates, then move to relation-search for anything the broad sweep didn't surface.
1. **Grow the candidate list (relation-search).** For each seed label/artist, search for related/similar labels or artists (e.g. "labels similar to [seed label]", "artists like [seed artist]"). Add new names to **Candidates** with `Status = no link found`, `Last Checked = today`. Skip candidates already in the sheet.
2. **Check candidates for a link — cheapest method first:**
   - a. **Slug guess first, via the browser tool — not `curl`/`requests`.** `tstack.app` returns 429 on plain HTTP clients (confirmed directly — even a single spaced-out `curl` gets rate-limited), so guesses must be loaded through `browser_open`/the web-browser agent, which renders fine. Derive 2-3 slug variants of the name (lowercase, strip spaces/punctuation, try with/without "records"/"the") and open each; a 404 heading means no match.
   - b. **Verify before trusting the guess.** Only accept a guessed URL if the page's displayed label/artist name actually matches the candidate — a resolving URL alone is not proof, a different party may hold that slug.
   - c. **Web search fallback**, only if no slug guess resolves and verifies.
   - **Generic single-word names are a dead end for search** (e.g. "ACCESS", "Issues" — confirmed after a genuinely wide pass: direct slug guesses, web search, Linktree/social search all came up empty or ambiguous). If a candidate's name has no distinguishing detail (a known associated artist, city, or genre tag to anchor the query) and the first real search attempt turns up nothing concrete, don't keep re-running the same generic query every week — mark it `dropped` after one thorough attempt rather than burning budget on repeat searches with the same failure mode.
   - Only re-check a candidate if `Last Checked` is more than `candidate_recheck_days` ago — don't re-search the same unresolved candidate every week.
   - **Budget**: stay within `search_budget_per_run` (web searches and browser loads) per run. If the budget runs out, stop and log which candidates were skipped — do not silently under-report coverage.
3. **Promote confirmed links.** When a candidate resolves to a real, verified, currently-open inbox, append it to **Labels** (dedupe by normalized URL — strip `www.`/scheme/trailing slash before comparing) and set the Candidates row `Status = link found`.
4. **Re-verify existing Labels liveness + flag expiring windows.**
   - Check that each inbox is still open (not paused or 404'd).
   - **Look for countdown/expiry indicators** — phrases like "X h remaining", "closes in", "open until", "X days left", or any visible timer on the page. If found:
     - Update the label's Notes in the Labels sheet with the expiry text and today's check date.
     - Add it to the **URGENT** section of the email summary (step 5).
   - Do not assert a deadline if no expiry text is visible — say "no expiry shown" and re-check next run.
5. **Email summary.** Send a Gmail summary to `notify_email` with these sections:
   - **⚠️ URGENT — Closing Soon** (if any expiring labels found): label name, link, expiry text. Flag these first so the user can act before the window closes.
   - New Labels confirmed this run.
   - Candidates promoted to Labels.
   - Labels that appear closed (re-check or remove).
   - Candidates skipped due to budget.
   Do not attempt any submission in this step.

## On-demand submission (only when the user asks, in a live session)

**Workaround for `browser_upload` MIME bug:** Playwright's `setInputFiles` creates File objects with `type` as an own instance property (empty string), bypassing any `Blob.prototype` getter patch. The fix is a `fetch` interceptor injected via `browser_eval` **before opening the form** — it catches the `/api/track/upload` POST and backfills the missing `format` field from the filename extension. With this interceptor in place, `browser_upload` works correctly and no manual file attachment is needed.

```js
// Inject this via browser_eval before any form interaction
const _orig = window.fetch;
window.fetch = function(url, opts) {
  if (String(url).includes('/api/track/upload') && opts?.body) {
    try {
      const b = JSON.parse(opts.body);
      if (!b.format) {
        const ext = (b.filename || '').split('.').pop().toLowerCase();
        b.format = { mp3: 'MP3', wav: 'WAV', aiff: 'AIFF', flac: 'FLAC' }[ext] || 'MP3';
        opts = { ...opts, body: JSON.stringify(b) };
      }
    } catch {}
  }
  return _orig.call(this, url, opts);
};
```

### Submission flow (per label, in sequence)

1. **Build the queue.** Read the **Labels** tab. Cross-reference the **Submissions** tab and the Trackstack Sent view (`https://my.trackstack.app/workspace/sent`) to exclude labels that already have a pending or completed submission for this track. **Prioritize labels with expiry notes** (sort them first in the queue). Present the queue to the user before starting.

2. **For each label in the queue:**

   a. **Navigate.** Open `tstack.app/<handle>` in the container browser.

   b. **Inject the fetch interceptor** via `browser_eval` (snippet above). Do this before touching the form or attaching a file.

   c. **Attach the file** via `browser_upload` targeting `input[type=file]`.

   d. **Fill the form:**
      - Display title: track title
      - Email: `sender.email` from config
      - Genre: exact match to the label's `Genre/Style` tag from the Labels sheet. If the exact genre isn't in the form's dropdown, snapshot the genre picker and pick the closest available option. Log any substitution in the submission Notes.
      - Leave artist name blank (Trackstack auto-populates from email).

   e. **Fill the Sender Profile** (if the section is visible/expanded after the genre picker is opened):
      - If `sender.instagram_handle` is set in config: fill the Instagram field with `https://instagram.com/{handle}`.
      - If `sender.spotify_artist_url` is set in config: fill the Spotify field with the URL.
      - If a label shows **"⚠️ Instagram Required!"** and `sender.instagram_handle` is empty: **skip this label**. Update its Notes in the Labels sheet with "Skipped — Instagram handle required; add to config.json sender.instagram_handle." Do not log a Submissions row. Continue to the next label.

   f. **Send.** Click the Send button. Do not ask for confirmation.

   g. **Check the result.**
      - **Success** ("Tracks Sent" heading appears): append a row to **Submissions** — Label Name, exact filename, today's date, "Sent", any notes (e.g. genre substitution). Then proceed to the next label.
      - **Any error** (UPLOAD ERROR banner, unexpected state, network failure): **stop immediately**. Surface the full error text, the label name, and the captured network log to the user. Do not attempt the next label. Do not log a Submissions row for the failed label.

3. **After all labels complete.** Send a Gmail summary to `notify_email` listing each label submitted, the track sent, any genre substitutions, and any labels skipped (with reason).

## Notes
- Submitting and reading Sent both require the user's logged-in Trackstack browser session.
- Track files the user uploads live in `/workspace/uploads/`.
- The weekly cron run never sends anything — it only discovers, logs, and emails a summary. Submission is a separate, user-initiated action.
- `browser_upload` works correctly on Trackstack forms **when the fetch interceptor is pre-installed** (see above). Without it, `setInputFiles` produces a File with empty MIME type → missing `format` field → server 500. Bug report filed with Gamut 2026-07-29.

## New user intake (runs automatically on first session)

**First-run detection:** At the start of any session, read `config.json`. If `sender.email` is still `"YOUR_EMAIL@example.com"` (the previous owner's email), or if `spreadsheet_id` is still the original value (`YOUR_GOOGLE_SHEET_ID`), immediately launch the setup wizard below before doing anything else. Do not proceed to discovery or submission until setup is complete.

**Setup wizard — ask in order, update `config.json` after each confirmed answer:**

Ask the user the following and update `config.json` with their answers:

1. **Trackstack account** — ask if they already have a Trackstack account at trackstack.app. If no, direct them to sign up (free) at `https://trackstack.app` and come back once done. If yes, continue.

2. **Email** — their Trackstack account email → update `sender.email` and `notify_email`. Then verify it resolves against Trackstack: open `tstack.app/grittyrecords` in the browser, inject the fetch interceptor, and watch the `/api/sender/verify` response. If `verified: true`, confirmed. If not, ask them to double-check the email.

3. **Instagram handle** (optional) — "Some labels require an Instagram handle to accept submissions. Do you have one you'd like to add?" → if yes: store as `sender.instagram_handle` (just the handle, e.g. `yourname` — no `@` or URL). If no/skip, leave `""`.

4. **Spotify artist URL** (optional) — "Do you have a Spotify artist page?" → if yes: store full URL as `sender.spotify_artist_url`. If no/skip, leave `""`.

5. **Discovery genres** — "What genres do you make? (e.g. House, Tech House, Minimal Deep Tech, Techno)" → update `discovery_genres`. Use Trackstack's genre tag names where possible.

6. **Seed labels** — "Name 2-5 labels in your genre that you already know accept demos — these anchor the weekly discovery search." → update `seed_labels` with name + known handle (if they know it) or just name.

7. **Google Sheet setup:**
   - Ask the user to create a new, empty Google Sheet in their own Drive and paste the URL.
   - Extract the spreadsheet ID from the URL → update `spreadsheet_id` and `sheet_url`.
   - Build the three tabs from scratch using `tabs` in `config.json` as the schema: run
     `sheet.py ensure_tab Labels`, `ensure_tab Candidates`, `ensure_tab Submissions`, then
     write each tab's `columns` list as row 1. Do not ask the user to copy anyone else's sheet.
   - Verify the connection: run `sheet.py read Labels` — if it returns rows, the sheet is working. If it errors, check that Google Sheets is connected as an account in Gamut Settings.

8. **Track file** — "Upload the MP3 or WAV you want to submit to labels — just attach it to this chat." Wait for the file upload. Verify it landed in `/workspace/uploads/` and is a valid audio file (non-zero size). Note the exact filename — this is what gets submitted and logged.

9. **Connected accounts check** — verify Google Sheets and Gmail are connected (needed for sheet writes and the weekly email summary). If either is missing, say: "Head to this agent's Settings → Connections and connect your Google account for Sheets and Gmail. Come back once that's done."

**Setup complete when:** `sender.email` is confirmed, `spreadsheet_id` is the user's own copy, at least one seed label is set, and a track file is in `/workspace/uploads/`. Confirm everything looks right in a short summary before running the first discovery pass.

Do not proceed to discovery or submission until all required fields are set.

## Handoff to a new owner (e.g. via Export Full Agent)

1. **Run new user intake** (section above) with the new owner before they start using the agent.
2. **Sheet**: the tracker is shared "Anyone with link → Viewer". The new owner should `File → Make a copy` in their own Google Drive — preserves all discovered rows, gets a new spreadsheet id. Do not share edit access on the original.
3. **Connected accounts**: the new owner must connect their own Google Sheets and Gmail accounts — these don't transfer with an export.
4. **`/workspace/uploads/`**: remove the previous owner's track files. The new owner needs to upload their own.
5. **Memory files** (`project-label-discovery`, `user-profile`, `reference-trackstack`): review and redact anything specific to the previous owner before the new owner sees it.
6. **Browser profile** (`/workspace/.browser-profile/`): NOT included in exports, but it does
   persist in a live workspace and can contain cookies and a Chrome `Login Data` credential
   store. Never share a workspace directly. Verify it is absent before handing anything off.
7. **Scheduled tasks do not survive export.** The new owner must recreate the weekly schedule
   after setup. Confirm with `list_scheduled_tasks` and re-create if empty.
8. **`/workspace/.env` and connected accounts do not transfer.** The new owner connects their
   own Google Sheets and Gmail before the first run, or `sheet.py` will fail with
   `No environment file found`.
6. **Scheduled task**: cron carries over — confirm the schedule and timezone still make sense for the new owner.
