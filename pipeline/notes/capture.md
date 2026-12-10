# Capture protocol: implementation notes for the methods section

Status: pilot protocol `pilot-0.1`. Checked and tested on 2026-12-09. Code is in `pipeline/vibecap/capture/`.

## What a capture is

One capture is one attempt to archive and measure one app, identified by its `app_id`, at one point in time. It produces:

- one directory, `captures/platform=<p>/<app_id[:2]>/<app_id>/<capture_id>/`, laid out as in DESIGN.md;
- one row in the `captures` table.

Every batch runs inside a provenance run of `kind=capture`. The run records:

- the parameters: concurrency, sample name, the per-platform cap, the hard timeout, and whether Lighthouse and browsertrix were enabled;
- the counts per final status.

Every `meta.json` stamps `config_hash`, `protocol_version` and `tool_versions`. `tool_versions` holds the browsertrix image digest and crawler version, the Playwright and Chromium builds, axe-core, the pinned Lighthouse version, Python and the library versions, and the git commit plus its dirty flag.

## Order of visits per app (all from one vantage point, seconds apart)

0. **robots.txt** of the app's origin, checked for the agent token `CornellVibeDatasetResearch`.
   - If the entry URL is disallowed, nothing else is fetched. The capture gets status `blocked` with detail `robots_txt_disallow`.
   - An SPA that serves `index.html` for `/robots.txt` counts as having no rules.
   - Priority pages that robots.txt disallows are never selected. browsertrix also runs with `--useRobots`.
1. **Raw fetch.** A plain HTTP GET with no JavaScript, saved as `derived/raw.html`. Status, redirect chain and security-relevant headers go into `meta.raw`.
2. **Probe render.** Playwright desktop, with a short settle: networkidle capped at 8 s, then a 2 s wait. It is used for two things:
   - **Status classification** (`status.py`). If the result is not `ok`, the capture stops here and keeps the evidence: raw HTML, a desktop viewport screenshot, the rendered DOM, the HTTP status and the final URL.
   - **Priority-page selection.** The probe collects same-origin `<a href>` links from the rendered DOM, so SPA links are found too. It then picks up to 5 pages:
     - First, one page per category, in this order: pricing, signup/login, contact/forms, about, privacy/terms.
     - Then other internal links, navigation links first and otherwise in DOM order.
     - Matching is on word tokens of the URL path and of short link labels (4 words or fewer).
     - Fragment-only links (`#section`) and file downloads are excluded.
3. **browsertrix-crawler** 1.15.5, pinned by digest. It crawls exactly the entry URL plus the selected pages as seeds with `--scopeType page`, so it follows no links of its own. Other settings:
   - flags: `--generateWACZ --text to-pages --screenshot view --blockRules <block_media_regex> --sizeLimit 30MB --timeLimit 180 --pageLoadTimeout 60 --postLoadDelay 2 --behaviors autoscroll,autofetch --behaviorTimeout 20 --pageExtraDelay 1 --workers 1 --userAgent <config UA> --lang en --logging stats,jserrors,debug`;
   - `--lang` only accepts ISO-639-1 codes, so the value is `en`, not `en-US`;
   - the container is not bind-mounted: the WACZ and the pages/reports are copied out with `docker cp`, then the container is removed;
   - blocked media requests come from the crawl log's `blocking` context and are stored in `meta.blocked_requests_wacz`;
   - the whole filtered crawl log is kept as `derived/browsertrix_log.jsonl.zst`. This file is not in the DESIGN table.
4. **Instrumentation pass** (`instrument.py`): Playwright 1.58 with Chromium 145, headless, locale en-US, timezone America/New_York. It runs three contexts:
   - **Desktop, 1440×900, with a HAR recorded.** Settle = DOMContentLoaded → load, capped at 60 s → networkidle, capped at 15 s → a fixed 4 s wait. Then, in order:
     1. cookies and storage, before any interaction;
     2. viewport PNG;
     3. consent detection;
     4. DOM;
     5. fingerprints;
     6. visible text blocks;
     7. styles and the palette (quantized from the viewport PNG);
     8. links;
     9. the CDP `Accessibility.getFullAXTree` tree;
     10. axe-core;
     11. a slow auto-scroll followed by a full-page screenshot, cut at a height of 16 000 px and saved as WebP at quality 80;
     12. a second DOM snapshot at t0+15 s;
     13. form serialization, which is last because it opens comboboxes.
   - **Mobile, 390×844**, with `isMobile` and touch enabled, DPR 1, and a Chrome-Android UA that carries the same research token. It produces a viewport PNG, the DOM, axe-core results and a full-page WebP.
   - **JS disabled, desktop.** It produces the DOM and a viewport PNG.

   Two more rules apply to the instrumentation pass:
   - **Network log.** The log comes from a CDP `Network` session. `encoded_bytes` comes from `loadingFinished.encodedDataLength` and `decoded_bytes` is the sum of `dataReceived`. A request is third-party when its registrable domain differs from the page's. Registrable domains come from tldextract's bundled Public Suffix List snapshot, with no network fetch, so results are reproducible.
   - **Media blocking.** Media is aborted at the route layer, either because the URL matches `block_media_regex` or because the resource type is `media`. Each aborted request is logged to `skipped_media.jsonl`. For up to 10 distinct media URLs per app a cheap HEAD request records the content length.

   Service workers are blocked so that every request passes through the logged route. This differs from browsertrix, which does not block them.

   axe-core 4.14.1 is injected with CDP `Runtime.evaluate`. That method is not subject to the page's CSP, so no CSP bypass is needed and the page is measured as served. axe runs its default rule set. Violations and incomplete results are stored in full, capped at 50 nodes per rule. Passes and inapplicable rules are stored as rule id, tags and node count. A summary counts WCAG 2.0, 2.1 and 2.2 A/AA violations.
5. **Lighthouse 13.7.0** (optional; `--lighthouse` / `lighthouse.run_for_capture`). It uses Playwright's Chromium through `CHROME_PATH` and runs a live re-visit for both the desktop and mobile presets. The emulated UA is our UA, and the media globs are blocked. There are two modes:
   - Accessibility, best-practices and SEO run in parallel with other work and are written to `lighthouse_<preset>.json.zst`.
   - Performance runs strictly serially across the whole machine, guarded by a thread lock plus an `fcntl` file lock, and is written to `lighthouse_perf_<preset>.json.zst`. A concurrency test showed two performance runs taking 2 × ~10.5 s in sequence.

   Screenshot audit payloads are dropped. Mode, preset and categories are stored in the report's `vibecap` block.

**Methods wording.** Each app is visited 3 times within about 1–2 minutes: the probe, browsertrix, and instrumentation. Lighthouse adds 2 or 4 more visits. All live-only measures, such as console messages, cookies, HAR timings, screenshots, axe results and forms, come from the instrumentation pass. The WACZ is the replayable archival record.

## Status vocabulary and rules (`status.py`)

Rules are applied in order and each has a stable detail code:

1. **Network errors**, when both the raw fetch and the render fail:
   - DNS failure, connection refused, a TLS certificate error or too many redirects give `dead / net:<err>`;
   - a timeout gives `error / timeout`.
2. **Bot challenges** give `blocked`:
   - a `cf-mitigated: challenge` header, Cloudflare "Just a moment…", the Vercel Security Checkpoint, CAPTCHA markers or "Access Denied" pages;
   - CAPTCHA markers only count on small pages, so a contact form with reCAPTCHA is not a challenge;
   - HTTP 429 also gives `blocked`.
3. **Platform placeholders** give `dead / <code>`. They are matched on the rendered title and visible text, and only on small pages. These were verified live on 2026-12-09 against nonexistent subdomains:

| Platform | HTTP | Placeholder (verified) | Detail code |
|---|---|---|---|
| Lovable (`*.lovable.app`) | 404 | title "Project not found", "No Lovable project found at this address." | `lovable_project_not_found` |
| Base44 (`*.base44.app`) | 404 | JSON `{"message":"App not found"}` | `base44_app_not_found` |
| Replit (`*.replit.app`) | 404 | title "This app isn't live yet" | `replit_not_live` |
| Meku (`*.meku.app`) | 404 | "OOPS! Page Not Found" | `meku_page_not_found` |
| Vercel (`*.vercel.app`) | 404 | "404: NOT_FOUND … DEPLOYMENT_NOT_FOUND" | `vercel_deployment_not_found` |
| Netlify (`*.netlify.app`) | 404 | "Site not found … doesn't exist on Netlify" | `netlify_site_not_found` |
| Bolt (`*.bolt.host`) | **200** | title "Website Not Found - Bolt" | `bolt_host_not_found` |
| Figma Make (`*.figma.site`) | 404 | plain "Not Found" | `http_404` |

   Rules for GitHub Pages, Firebase, Cloudflare Pages, Heroku, Render, Railway, Surge, websim and parked or expired domains are written from public documentation and have not yet been verified live.
4. **Login walls** give `login_wall`:
   - HTTP 401 or 407;
   - a redirect to an auth host, such as Google accounts, vercel.com or replit.com;
   - a redirect to a `/login`, `/auth` or `/sign-in` path combined with a password field or sign-in text;
   - a page that shows only a login form.

   A common pattern in the tests was Base44 and Lovable apps that redirect `/` to `/login?from_url=…`.
5. HTTP 404 or 410 gives `dead`. HTTP 403 gives `blocked`. HTTP 5xx gives `dead / http_<code>_retryable`. These should be retried on a later pass; for example, the old `*.gptengineer.run` hosts returned Cloudflare 522.
6. Anything else is `ok`. A render with fewer than 20 visible characters and no images keeps status `ok` but gets `status_detail=blank_render`.
7. The worker downgrades a capture to `partial` in these cases:
   - any instrumentation step failed;
   - browsertrix produced no WACZ;
   - the entry page inside the WACZ has HTTP ≥400 even though the probe saw 200. This means we were rate-limited or blocked mid-capture; it happened in a test against a non-vibe control site after repeated visits.

   `status_detail` lists the failed steps.

## Robustness and politeness

- **Process isolation.** Each capture runs in its own subprocess (`python -m vibecap.capture.worker _one …`) in a new process group.
  - The parent kills the whole group after `hard_timeout_s`, which defaults to 900 s. It then removes the docker container and marks the row `error / hard_timeout`.
  - Tested with a 20 s limit: the row and `meta.json` were written, and no container or Chrome process was left behind.
- **Concurrency.** At most N captures run in parallel (CLI `-j`), and at most `CAPTURE_MAX_PER_PLATFORM_CONCURRENT` (2) per platform.
- **Resumable.** Apps that already have an `ok` capture in the same `sample_name` are skipped unless `force` is set. Tested: re-submitted apps were skipped.
- **Request pacing.** Within one app, page navigations are sequential: browsertrix uses 1 worker with a 1 s delay between pages, and the instrumentation contexts run one after another. Subresources load as they would in a normal browser.
- **What we never do.** No logins, no typing, and no form submission. During form serialization:
  - a capturing `submit` listener cancels all submissions;
  - every non-GET request is aborted at the network layer and logged with reason `forms_phase_non_get_blocked`;
  - only combobox and listbox triggers are clicked (never `type=submit`), and each is closed with Escape.
- **What we store.** Cookies are stored without values, and storage as keys and value lengths only. No backend is queried: Supabase and Firebase are detected only by request host.

## Test results (2026-12-09, scratch archive)

**Batch 1: 9 apps, concurrency 4, with Lighthouse a11y/BP/SEO.** Total ~2 min wall time.

| App | Platform | Status | Pages | Time | Size |
|---|---|---|---|---|---|
| ai-debate.lovable.app | lovable | ok | 1 | 64 s | 0.4 MB |
| legacy-coin-vintage-landing-23.lovable.app | lovable | ok | 1 (anchor links only) | 68 s | 6.9 MB |
| trade-mind-…base44.app | base44 | ok | 1 | 66 s | 2.6 MB |
| stellar-nova-7ku.meku.app | meku | ok | 6 | 105 s | 1.6 MB |
| rezido-u9e0.bolt.host | bolt | ok | 1 | 67 s | 4.6 MB |
| pickmea.netlify.app | Lovable via GitHub | ok | 1 | 61 s | 5.5 MB |
| nfldrafthq.com | Replit custom domain | ok | 6 | 118 s | 9.3 MB |
| cubeslide.replit.app | replit | dead / `replit_not_live` | n/a | 3.6 s | n/a |
| zz9-nonexistent….lovable.app | lovable | dead / `lovable_project_not_found` | n/a | 3.5 s | n/a |

**Batch 2: 13 apps, no Lighthouse.** Results:
- 6 ok: a Lovable app, a Meku app, 2 custom domains, a Netlify app and the w3schools control;
- 2 login_wall: Base44 apps redirecting to `/login`;
- 1 `blocked / robots_txt_disallow`: a Base44 app whose robots.txt is `Disallow: /`;
- 2 `dead / http_522_retryable`: the `*.gptengineer.run` hosts;
- 1 dead with a DNS failure;
- 1 `dead / vercel_deployment_not_found`;
- 2 apps were correctly skipped as already ok.

**Batch 3: 8 apps.** Results:
- 4 ok. Priority pages were found as expected, for example braincampusuk.lovable.app → `/pricing`, `/auth`, `/contact`, `/about`, `/privacy-policy`;
- 3 login_wall;
- 1 dead (DNS).

Typical timings:
- `ok` capture, single page, no Lighthouse: ~40–45 s, made up of probe 4 s, browsertrix 8 s and instrumentation 29 s. The instrumentation time is dominated by the fixed 15 s second snapshot plus the settle waits.
- 6-page crawl: browsertrix takes 50–60 s, for a total of 90–130 s.
- Lighthouse adds about 22 s for both presets.
- Non-ok captures take 1–7 s.

Typical sizes for an `ok` capture: 0.4–9 MB, of which the WACZ is 60–90 %.

## Known biases and limitations

- **The robots.txt policy excludes some apps.** Some Base44 apps serve `Disallow: /`, apparently set per app, and they are excluded as `blocked / robots_txt_disallow`. This exclusion is probably correlated with owner intent (unlisted or private apps). Report the rate per platform.
- **Priority-page selection relies on `<a href>`.** Apps that route with buttons and `onClick` handlers expose no links, so they get a 1-page WACZ even though they may have more routes. One-page landing pages that use `#anchor` navigation are correctly crawled as 1 page. The number of routes found is a build-effort feature, so this undercount biases simple-looking apps toward looking even simpler.
- **Keyword heuristics are imperfect.** Example: a sports site's `/team-needs` page was classed as "about".
- **Login walls are recorded with evidence only** (screenshot and DOM of the login page). Their app UI behind the login is out of scope.
- **Consent detection** uses known CMP selectors, including shadow-DOM CMPs such as Usercentrics, plus a heuristic for fixed or sticky elements. A heuristic hit is kept only if it has an accept, reject or settings control and the word cookie, consent or tracking. Small floating "cookie settings" widgets are recorded separately as `small_consent_widgets`. Our vantage point is in the US, so EU-only banners are not shown and are therefore not observed.
- **JS-off renders of SPAs** are almost always blank. That is expected, and is itself a measure.
- **Lighthouse audit scores for a11y, best practices and SEO are often identical across desktop and mobile.** This is expected, because those categories do not depend on the viewport.

## Open issues

- Placeholder rules for GitHub Pages, Firebase, Render, Railway, Heroku, Surge and websim are unverified.
- There is no retry policy yet for `*_retryable` 5xx results or for `partial` captures; the integrator should add a retry pass.
- WACZ and live pass are separate visits. Rotating content can differ between them, and the t+15 s DOM diff documents this for the live pass only.
