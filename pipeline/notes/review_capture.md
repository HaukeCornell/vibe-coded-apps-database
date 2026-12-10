# Capture review: fidelity and safety (2026-12-09)

This review covers the 48 e2e captures in `build/integ` and one 3-app re-run after the fixes. Paths below are relative to the scratchpad `build/review_cap`.

## What I checked
- **WACZ replayability:**
  - All 34 ok WACZs open with `zipfile` and have `datapackage.json`, `pages/pages.jsonl`, `indexes/index.cdxj`, the screenshot WARC and the crawl log.
  - Every same-origin `<script src>` and stylesheet/modulepreload in the rendered DOM has a WARC response record. The only exceptions are `nomodule` polyfills, which Chrome never fetches, and one stylesheet that returns 404 on the live site, which is the app's own bug.
  - Entry pages are recorded with status 200.
- **Screenshots:**
  - Dominant-colour share was computed for every desktop and mobile viewport PNG. I looked at the outliers by eye: they are real sparse pages, not blank pre-render shots.
  - Mobile screenshots are 390×844 with `is_mobile`, touch and a Chrome-Android UA.
- **Status rules:** I curl-checked 9 apps: rocket/netlify 404, gptengineer 522, vercel 451, replit 404, a Vercel SSO 302, a 200 login page and a DNS failure. All match their classification.
- **Consent:** 4 detections, all true banners.
- **Forms:** no non-GET requests appear during the forms phase.
- **Cookies and storage:** cookies are stored as value lengths only, storage as key lengths only.

## Defects fixed
1. **Streamed video leaked into WACZs.**
   - Problem: the block regex missed HLS and DASH. hls.js loads `.m3u8` playlists and `.ts` segments by XHR, and browsertrix archived them. In jrprovement.lovable.app (Wistia) 2.8 MB of the 6.5 MB WACZ was video; in a bolt app (Voomly) it was 1.7 MB.
   - Fix: `config.block_media_regex` now also matches `m3u8|mpd|m4s` followed by `?`, `/` or end of URL. The same patterns were added to `lighthouse.MEDIA_GLOBS`.
   - Verified: the re-run WACZ has 0 media records, is 3.8 MB, and logs the blocked playlist in `blocked_requests_wacz`.
   - **This changes `CONFIG_HASH`.** Consider bumping `protocol_version` before the pilot.
2. **The HAR kept cookie values.**
   - Problem: `har.json.zst` kept `Cookie` and `Set-Cookie` values, HAR `cookies[]` values and `postData`, which contradicts the DESIGN rule to store cookies without values.
   - Fix: `instrument._scrub_har` redacts cookie and auth header values (it keeps their lengths), reduces `cookies[]` to name + value_length, and replaces post bodies with their length. If scrubbing fails, no HAR is written and the step error makes the capture `partial`.
   - Verified: 0 values remain in the re-run HARs.
   - Old captures in `build/integ` are unchanged.
3. **Some placeholder rules could mark live apps dead.**
   - Problem: unverified platform rules also fired on HTTP 200 pages from any host. Examples are Cloudflare Pages "Nothing is here yet", Heroku "There's nothing here, yet." and "App not found" / "Project not found". These are ordinary empty states of small live apps.
   - Fix: a platform rule now needs HTTP ≥ 400 or that platform's own host (`status.PLACEHOLDER_HOSTS`). The Bolt title "Website Not Found - Bolt" is still accepted on any host, because that placeholder is served with 200.
   - All verified placeholders still classify correctly (unit-checked).
4. **OAuth-only sign-in pages were marked `ok`.**
   - Example: the v0 "Sign in with Vercel" page, which has 16 visible characters and no password field.
   - Fix: a new rule gives `login_wall / oauth_login_only` when a page has fewer than 120 visible characters and contains "Sign in with / Continue with <provider>".
5. **Lighthouse performance runs were only serial among themselves.**
   - Problem: a `--perf` run could overlap a capture batch or a parallel audit run.
   - Fix: `capture_many` and the audit `run_many` now hold a shared `flock` on the same lockfile, and performance takes the exclusive side, so a perf run waits for both. Tested: the perf lock waited 4 s for a shared holder.
6. **Repeated blocked-media URLs lost their mime.** The second (mobile) row for a URL had no `mime`, because the HEAD cache stored only the length. `_head_lengths` now caches the mime as well.

## Not fixed (noted)
- **The WARC records keep `Set-Cookie` and `Cookie` headers with values.** This is inherent to a faithful archive. Restrict who can access the WACZs, or document it.
- **The forms-phase guard does not cover WebSocket frames,** for example Supabase realtime. Clicking a combobox can't type anything, so the risk is low.
- **`page.evaluate` calls (consent, text, styles) have no per-call timeout.** A page whose main thread hangs is only stopped by the 900 s hard timeout, which leaves just the minimal `meta.json`.
- **Consent button classification:** a CMP tab labelled "Consent" is classed as `accept`. The area ratio is unaffected because it uses the largest button of each kind. "Consent" is kept in the accept list because Google Funding Choices uses it as its accept label.
- **browsertrix `--blockRules` is case-sensitive,** so `.MP4` would not be blocked there. The instrument pass uses `re.I`.
- **Lighthouse can lose `meta.json` updates.** `run_many` reads and rewrites `meta.json` without a lock, so two concurrent `lighthouse` invocations on the same capture can drop each other's update.

## Re-run (3 apps, `-j 3 --lighthouse`)

| App | Result |
|---|---|
| jrprovement.lovable.app | ok in 104 s, 6 pages, no video in the WACZ |
| text-guard.com | ok in 136 s, 6 pages |
| v0-sign-in-with-vercel-template | `login_wall / oauth_login_only` in 4 s |

Lighthouse audits succeeded for both ok captures, and no step errors were recorded.
