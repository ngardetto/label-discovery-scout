# Label Discovery Scout

A Gamut agent that finds open Trackstack demo inboxes for a given genre, logs them to a
Google Sheet, and submits a track to each one. Runs on a weekly schedule.

**Get the importable agent file:** [v1.0 release](https://github.com/ngardetto/label-discovery-scout/releases/tag/v1.0) — download `Label_Discovery_Scout-template.agent` and import it into your Gamut workspace, no need to clone this repo.

## What it does

- Searches for Trackstack label inboxes and checks whether they're currently open
- Logs new finds to a Google Sheet, flagging inboxes closing soon
- Emails a weekly summary of new labels and submission results
- Submits a chosen track to each open inbox, skipping and logging any that need
  information it doesn't have

## Setup

See [docs/GETTING-STARTED.md](docs/GETTING-STARTED.md).

On first run the agent detects the placeholder values in
`.claude/skills/trackstack-label-tracker/config.json` and walks you through a setup wizard:
Trackstack email (verified against a live inbox), optional Instagram/Spotify, genres, seed
labels, and building your own Google Sheet with the three tabs defined under `tabs` in that
same config. Nothing is shared with the previous owner.

You'll need a Gamut account, a Google account connected for Sheets + Gmail, and a
Trackstack account.

## Notes on the browser upload bug

Gamut's `browser_upload` attaches files without a MIME type, which breaks Trackstack's
submission endpoint. The agent works around this with a `fetch` interceptor that backfills
the missing `format` field. Details:

- [docs/bug-report-gamut-browser-upload.md](docs/bug-report-gamut-browser-upload.md)
- [docs/workaround-test-results.md](docs/workaround-test-results.md)

If Gamut ships a `mimeType` parameter on `browser_upload`, the interceptor can be removed.

## What's not in this repo

Session transcripts, connected-account config, and the test audio file have been stripped.
You'll supply your own Sheet ID, credentials, and track.
