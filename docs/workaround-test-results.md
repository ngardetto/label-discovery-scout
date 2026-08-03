# Workaround Test Results — `browser_upload` MIME bug

**Date:** 2026-07-29  
**Tested against:** `tstack.app/grooveism` (Trackstack public submission form)

---

## Option 1: Patch `Blob.prototype.type` getter — FAILED

```js
const d = Object.getOwnPropertyDescriptor(Blob.prototype, 'type');
Object.defineProperty(Blob.prototype, 'type', {
  configurable: true,
  get() {
    const orig = d.get.call(this);
    if (orig) return orig;
    const ext = (this.name || '').split('.').pop().toLowerCase();
    return { mp3:'audio/mpeg', wav:'audio/wav', ... }[ext] || '';
  }
});
```

**Result:** `/api/track/upload` still returned HTTP 500. `format` field still absent from payload.

**Why it failed:** The patch works correctly for `new File(['x'], 'x.mp3', {type:''})` — verified by synthetic test before the upload attempt. But Playwright's `setInputFiles` creates File objects via CDP at the browser/renderer process level, not through the JS `File` constructor. Those objects appear to have `type` set as an **own (instance-level) data property**, which shadows the `Blob.prototype` getter entirely. The patch is never consulted.

**Implication for the fix request:** Adding a `mimeType` parameter to `browser_upload` is still the right fix — the issue is upstream in how the File object is created, not patchable from page JS.

---

## Option 2: Intercept `fetch`, backfill missing `format` from filename — SUCCEEDED ✓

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

**Result:** Submission completed. Trackstack showed "Tracks Sent / Sent to Groove-ism" — the success screen that only appears after a 200 from `/api/track/upload` + a successful PUT to Cloudflare R2.

**How it works:** Trackstack's client reads `file.type` during file staging (React dropzone `onChange`) and stores the derived `format` string in component state. By the time it builds the `/api/track/upload` payload, `file.type` is long gone — the state value is what's missing. The fetch interceptor catches the outgoing JSON and backfills `format` from the filename extension before the request goes out. The server accepts it.

**Caveats:**
- Must be injected via `browser_eval` **before** the user (or automation) clicks Send — it only patches the in-page `fetch`, not a browser extension or network proxy.
- If Trackstack ever encrypts or signs the request body, this approach breaks.
- `duration` was missing from the payload in one earlier batch test (though present in all solo-file tests). If that recurs, the interceptor would need to also compute and backfill `duration` — which requires audio parsing outside the page context.

---

## Summary

| Option | Result | Reason |
|---|---|---|
| Blob.prototype.type getter patch | ✗ Fails | CDP-injected Files have `type` as an own property; prototype getter is never reached |
| fetch interceptor (backfill `format`) | ✓ Works | Backfills the missing field in the JSON payload before the request goes out |
| `mimeType` param on `browser_upload` | Not testable (Gamut-side fix) | Would be the clean fix — sets MIME at File creation time via Playwright's `setInputFiles({name, mimeType, buffer})` |
