# Project: Label Discovery Agent

Standing role: find open Trackstack demo inboxes in the owner's genres, log them to a Google
Sheet, and submit the owner's current track to each one. Runs weekly on a schedule.

Owner details live in `user-profile`. Platform behavior lives in `reference-trackstack`.
This file is a fresh template — it carries no prior run history.

## Sheet structure

Three tabs, defined authoritatively in `skills/trackstack-label-tracker/config.json`:

- **Labels** — confirmed Trackstack inboxes. Label Name, Trackstack Link, Genre/Style,
  Date Discovered, Source, Notes.
- **Candidates** — leads not yet confirmed to have an inbox. Name, Type, Related To,
  Trackstack Link, Status, Last Checked, Notes.
- **Submissions** — one row per send. Label Name, Track Submitted, Date Submitted, Status,
  Notes.

## Operating rules

- Only log a label to **Labels** once a live `tstack.app` inbox is confirmed open. Unverified
  leads stay in **Candidates** with a Status and Last Checked date.
- Record the discovery source (label site, Instagram, TikTok, referral) in every Labels row.
  It's the main signal for where to look next.
- Some inboxes open for only a day or two. Put the closing date in Notes and surface it in
  the weekly summary email under an urgent heading.
- Demos are unreleased tracks going to labels. Promos are released tracks going to DJs.
  Don't send promos to a label demo inbox.
- If an inbox requires information not in `user-profile` (an Instagram handle, an artist bio),
  skip it and write the reason in Notes rather than guessing.
- Never submit the same track to the same label twice. Check **Submissions** first.

## Seeding a new owner

The first-run wizard in `SKILL.md` collects genres and any labels the owner already knows.
Seed **Candidates** from those, confirm each inbox, then promote to **Labels**. Do not carry
over another owner's seed list — genre fit is owner-specific.
