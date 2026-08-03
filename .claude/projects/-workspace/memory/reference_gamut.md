---
name: reference-gamut
description: "Known Gamut platform bugs and workarounds, with filed bug report locations"
metadata: 
  node_type: memory
  type: reference
  originSessionId: ced6c1b8-9924-4f32-8d5e-176102d4bcce
  modified: 2026-07-29T22:31:10.837Z
---

## browser_upload MIME type bug

**Status:** Workaround confirmed. Bug report filed 2026-07-29.
**Report file:** `/workspace/bug-report-gamut-browser-upload.md`

**The bug:** `mcp__browser__browser_upload` (Playwright `setInputFiles` plain-path form) creates File objects in the page with an empty `type` (MIME) property. Sites that read `file.type` to derive format metadata (e.g. Trackstack's `format` field in `/api/track/upload`) receive an incomplete payload and return a server error. The tool itself reports success — the failure only surfaces as an app-level error.

**Root cause:** CDP-level `setInputFiles` sets `type` as an own data property on the File instance (empty string), which shadows `Blob.prototype.type`. Prototype-level patches cannot reach it.

**Confirmed workaround:** Inject a `fetch` interceptor via `browser_eval` before any form interaction. It backfills the missing `format` field from the filename extension:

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

This is Trackstack-specific (patches the `format` field in their API payload). For other sites that use `file.type` differently, a different interceptor or a different field may need backfilling. The general solution is a `mimeType` parameter on `browser_upload`.

**Requested Gamut fix:** Add `mimeType` parameter to `browser_upload`, defaulting to extension-inferred MIME. See full bug report for details.

**How to apply:** Any time `browser_upload` is used on a form where the site reads `file.type` server-side (audio, video, image upload flows), inject this interceptor pattern first. If an upload flow returns a server error despite the file being correctly attached, suspect the MIME type as the first variable to check.
