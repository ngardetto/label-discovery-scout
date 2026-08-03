---
name: reference-trackstack
description: Where Trackstack label links and submission history live
metadata: 
  node_type: memory
  type: reference
  originSessionId: 6d05b1c2-cd18-41ba-903c-5a587ecef7a3
  modified: 2026-07-29T21:11:03.214Z
---

Trackstack (the demo-submission platform) locations:

- **Public label inbox link:** `https://tstack.app/<handle>` (e.g. `tstack.app/grittyrecords`). This is what artists submit demos through; it's the "new link" to discover each week.
- **Sent / submission history:** `https://my.trackstack.app/workspace/sent` — the logged-in workspace "Sent" view shows every track submitted, to which label, and its status (e.g. "Not for us", "Cancelled", "Shortlisted"). This is the authoritative record of what has already been submitted.
- **Help center:** `https://help.trackstack.app`.

**Public submission flow — the API sequence on clicking SEND** (observed live 2026-07-28 on `tstack.app/grooveism`):
`POST /api/sender/verify` → `POST /api/inbox/can-send` → `POST /api/submission/public-limit` → `POST /api/user/upsert` → `POST /api/track/upload` → (S3 PUT) → submission created. On failure the client posts `/api/error` and `/api/track/rollback`.

- `/api/user/upsert` resolves the sender **by email against the real Trackstack account** — the returned `userId` is stable across browsers/sessions, it is not local browser state. `/api/sender/verify` likewise pre-populates the saved Sender Profile from the email alone, with no login.
- `/api/track/upload` carries **metadata only** (userId, displayTitle, filename, size, duration, genre, format) — no file bytes. It mints the presigned R2 URL; the actual bytes go via a separate cross-origin `PUT` directly to Cloudflare R2 (`ts-original-audio-prod....r2.cloudflarestorage.com`). The whole submission batch rolls back atomically if any single track's upload call fails — even tracks already successfully PUT to R2 are deleted.
- The red `UPLOAD ERROR: Please try again` banner = `/api/track/upload` returned **HTTP 500 with an empty body**. **Root cause (confirmed 2026-07-29):** Playwright's `setInputFiles` (the `browser_upload` tool) injects a File object with no MIME type. Trackstack's client derives the `"format"` field from `file.type` — when MIME is empty, `format` is absent from the payload and the server 500s. This is a **Gamut/Playwright tool bug**, not a Trackstack server fault. Confirmed by: delivering the byte-identical file to the user as a download, user selecting it via the native Browse button → succeeded immediately. Score: 5/5 failures via `browser_upload`, 4/4 successes via manual attach, same file.
- **`browser_upload` works on Trackstack forms provided the fetch interceptor is installed first** (see SKILL.md). The interceptor backfills the missing `format` field and was verified end-to-end 2026-07-29. Without it, uploads fail 5/5. A bug report was filed with Gamut requesting a `mimeType` parameter on `browser_upload`; if that ships, the interceptor can be removed. Manual attach remains the fallback if the interceptor ever stops matching Trackstack's payload.

**How to apply:** To check "already submitted?" cross-reference the Sent view and the tracking sheet. Reading Sent and submitting new demos both require the user's logged-in Trackstack browser session. See [[project-label-discovery]].
