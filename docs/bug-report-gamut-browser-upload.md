# Bug Report: `browser_upload` produces File objects that break audio-upload flows

**Component:** `mcp__browser__browser_upload` (Playwright `setInputFiles`)
**Severity:** Medium — silently blocks a whole class of task (file upload to sites that inspect file metadata)
**Repro site:** `https://tstack.app/grooveism` (Trackstack public demo-submission form)
**Date:** 2026-07-29  
**Status:** Workaround confirmed working (see below) — fix still recommended

---

## Summary

- Files attached to a page's `<input type="file">` via `browser_upload` are rejected by the receiving web app, while the **byte-identical file** attached by a human (native file picker or drag-and-drop) succeeds.
- Failure is deterministic: **5/5 failures** via `browser_upload`, **4/4 successes** via manual attach, same file, same form, same session.
- The tool reports success. The failure only surfaces later as a generic app-level error, so it reads as a broken file or a flaky backend rather than a tool defect.

## Symptom

- Trackstack shows `UPLOAD ERROR: Please try again`.
- Underlying cause: `POST /api/track/upload` returns **HTTP 500, empty body**.
- Client-side telemetry context: `public-submission-failed-upload` / `Failed to upload track to s3 :: Error: RequestError: Unknown Error`.

## Diagnosis

Instrumented `window.fetch` to capture request bodies for both attach paths. `/api/track/upload` is a **metadata-only** call (no bytes; it mints a presigned R2 URL). The captured payloads differ:

| Field | Manual attach (works) | `browser_upload` (fails) |
|---|---|---|
| `format` | `"MP3"` | **absent in all 5 attempts** |
| `duration` | `355.213083` | present in solo tests, absent in one batch test |
| `size` | `8529210` | `8529210` (correct) |
| `filename` | correct | correct |

- Bytes are intact — correct `size` reaches the server, audio parsed for duration.
- **Root cause:** Playwright's `setInputFiles` creates File objects via CDP (browser/renderer process level), setting `type` as an **own data property** on the instance with an empty string. This shadows `Blob.prototype.type` entirely — prototype-level patches cannot reach it. Trackstack's client derives `format` from `file.type`; when MIME is empty, `format` is absent, and the server 500s.

## Ruled out

- Corrupt/mangled file — md5 `8a95cfe2384d6eba49a934a652150a79` identical across both paths.
- Zero-byte upload bug — full 8,529,210 B consistently reported.
- Filename special characters — sanitized-name variant failed identically.
- Container IP / network blocking — manual-attach upload from the **same container browser** completed a 200 PUT to Cloudflare R2.
- Rate limiting — quota endpoint showed 4/20 used, 16 remaining.
- `Blob.prototype.type` prototype patch — tested and failed. CDP-injected Files have `type` as an own property; prototype getter is never consulted.

## Workaround (confirmed working — 2026-07-29)

Inject a `fetch` interceptor via `browser_eval` **before any form interaction**. It catches the `/api/track/upload` POST and backfills the missing `format` field from the filename extension before the request goes out:

```js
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

**Result with workaround:** Full end-to-end submission succeeded — `POST /api/track/upload` returned 200, bytes PUT to Cloudflare R2, "Tracks Sent" confirmation shown. Tested across two different labels (Groove-ism, Moan Recordings).

**Caveats:**
- Must be injected before the user (or automation) clicks Send.
- If a site uses signed/encrypted request bodies this approach breaks.
- The workaround patches a symptom (`format` field) not the root cause (empty MIME type). A `duration` field was also absent in one batch test — if that recurs for other sites, the interceptor would need audio-parsing to backfill it too.

## Requested fix

Expose a **`mimeType` parameter** on `browser_upload`. Playwright already supports the object form:

```js
await page.setInputFiles(selector, {
  name: 'track.mp3',
  mimeType: 'audio/mpeg',
  buffer: fs.readFileSync(filePath)
});
```

The tool currently only uses the plain-path form and doesn't surface `mimeType`. Adding this parameter would fix the root cause for any caller that knows the correct MIME type (derivable from file extension for audio/image/video). **Suggested default behavior:** infer MIME from the file extension automatically when `mimeType` is not explicitly passed, rather than leaving it empty.

## Secondary suggestion

A documented way to expose a container file at a temporary public CORS-enabled URL (e.g. `browser_serve_file(filePath)` returning a URL fetchable from a page context) would unblock in-page workarounds like `new File([await fetch(url).then(r=>r.arrayBuffer())], name, {type: 'audio/mpeg'})`. Currently no such mechanism exists — the dashboard server only serves on internal ports unreachable from the container browser.

## Impact / current state

With the `browser_eval` fetch interceptor workaround baked into the calling code, `browser_upload` works reliably on Trackstack. The workaround is site-specific and requires knowing which field to backfill — a proper `mimeType` parameter on the tool would be the general solution.
