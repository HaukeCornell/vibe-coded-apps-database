# Phase 1: Capture/Archiving Stack and Storage Design for the Vibe-Coded App Dataset

Date: 2026-12-09. Author: research subagent. Scope: which tools capture the sites, how Lighthouse runs at scale, how the storage is laid out, the data model, and the disk budget.
Labels: **VERIFIED** means I saw it myself (local command output, a fetched page, or the GitHub/Docker Hub API on 2026-12-09). **INFERRED** means my own reasoning or estimate, not checked against a source.

---

## 0. TL;DR

* **Primary stack: Webrecorder browsertrix-crawler 1.15.x in Docker, with an "instrumentation pass" written in Python Playwright that runs against a pywb replay of each capture.**
  * browsertrix-crawler runs one crawl per app capture and writes one WACZ per capture. That WACZ is the authoritative record: WARC inside, browser-rendered, SPA-capable, with screenshots, text and JS-error logging.
  * The Playwright pass then loads the **archived** copy through pywb proxy mode, in desktop and mobile profiles. It writes the rendered DOM, the accessibility tree, computed styles, axe-core results, HAR, cookies, more screenshots, and Lighthouse runs for the non-performance categories.
  * Lighthouse **performance** is a separate lane. It measures the live site, one run at a time, with fixed settings, on a stratified sample. PageSpeed Insights is the high-volume alternative.
* **Fallback: Harvard LIL Scoop**, which needs Node 22 and no Docker, and also produces single-page WACZ files. A further fallback is a custom Playwright + warcprox recorder.
* **Not recommended as the main stack:**
  * ArchiveBox: its WARC comes from wget, which does not run JavaScript, so it fails on SPAs. It also writes many small files per snapshot and is still a 0.9 pre-release.
  * SingleFile and monolith: they produce a single HTML file, not research-grade WARC, and do not support re-running the original JavaScript.
  * Brozzler: needs a RethinkDB cluster.
  * `wget --warc`: does not run JavaScript.
* **The disk matters most.** `/Volumes/LaCie` is **exFAT with a 256 KiB allocation block** (VERIFIED). Every small file therefore takes at least 256 KiB.
  * Recommendation: create an **APFS sparse bundle** (or a dedicated APFS partition) on the drive and put the archive inside it.
  * Keep the live crawl-queue and catalog databases on the **internal SSD**, which has 754 GiB free, and snapshot them to the HDD.
* **Cross-app dedup of JS/CSS bundles saves very little.** In a sample of 34 live apps, exact-hash dedup saved **2.0%** (VERIFIED, my measurement). Vite builds a content-hashed bundle per app, and only platform-injected scripts are identical across apps. Dedup is not worth engineering across apps. It is worth doing between **recaptures of the same app**.
* **Budget:** plan on about 4–6 MB per capture with media blocked and per-capture caps.
  * 100k apps ≈ 0.5 TB, which fits easily, including about 2–3 recaptures of a continuously scraped subset.
  * 500k apps ≈ 2.5 TB at 5 MB, which does not fit with headroom in 2.7 TiB. It fits only with tighter caps (about 3 MB per capture ≈ 1.5 TB) or a second disk.

---

## 1. Environment facts (VERIFIED locally)

| Item | Value | Source |
|---|---|---|
| Machine | Apple M4 Pro, 14 cores, 64 GB RAM | `sysctl` |
| Internal SSD | 926 GiB, 754 GiB free | `df -h /` |
| Tooling | system Python 3.9.6, Homebrew present; **no node, no docker, no uv** | `which` |
| External disk | LaCie 5.0 TB physical (`disk4`), **spinning HDD** ("Solid State: No"), USB | `diskutil` |
| Partitions | `disk4s2` APFS 1.5 TB holding a **Time Machine** volume; `disk4s3` **exFAT** "LaCie" 3.5 TB | `diskutil list external` |
| exFAT volume | 3.2 TiB total, 490 GiB used, **2.7 TiB free**; **Allocation Block Size 262144 bytes (256 KiB)** | `diskutil info`, `df` |
| Existing contents | Personal data, including a SteamLibrary, OLLAMA models and .mov screen recordings | `ls /Volumes/LaCie` |

Implications (INFERRED, from standard exFAT and macOS behaviour):

1. **Small-file waste.** Each file is rounded up to 256 KiB, so the average waste is about 128 KiB per file. A tree in the ArchiveBox style, or an extracted website with 50–200 files per capture, would waste 6–25 MB per capture, more than the capture itself. 500k captures × 100 files ≈ 6 TB of slack, which cannot work. Even 12 files per capture wastes about 1.5 MB per capture (≈ 0.75 TB at 500k).
2. **Weak features on exFAT.** It has no POSIX permissions, so every file shows as `rwx`, which is what we see. It also lacks hard links and journaling, and symlink support is poor. SQLite and DuckDB locking and WAL on exFAT over USB are risky; reported failures include [Lightroom's SQLite on exFAT](https://community.adobe.com/bug-reports-674/p-export-as-catalog-fails-to-external-exfat-ssds-on-macos-tahoe-26-5-2-works-to-internal-apfs-ssd-1633779), [QGIS/GeoPackage WAL on exFAT](https://lists.osgeo.org/pipermail/qgis-developer/2020-May/061266.html) and the [SQLite forum on USB drives](https://sqlite.org/forum/forumpost/1d6752587a?t=c). These are anecdotal.
3. **Slow random I/O.** A spinning HDD over USB gives roughly 100–200 IOPS. It is fine for writing large sequential files (WACZ) and scanning Parquet. It is poor for millions of small random reads and writes and for database indexes.
4. **Shared drive.** The drive also holds Time Machine and personal data. Reformatting the exFAT partition would mean moving 490 GiB first.

**Storage recommendation (in order of preference):**

* **A. Best: a dedicated APFS volume.** Move the 490 GiB off and reformat `disk4s3` as APFS (case-sensitive is optional). Better still, use a separate dedicated drive for research data, kept apart from Time Machine and the Steam library. This needs the PI's decision.
* **B. Pragmatic, no data moved: an APFS sparse bundle on the exFAT volume.** For example:
  `hdiutil create -size 2.5t -type SPARSEBUNDLE -fs APFS -volname VibeArchive /Volumes/LaCie/VibeArchive.sparsebundle`
  * The sparse bundle stores data as 8 MiB "band" files. That suits exFAT's 256 KiB clusters, and inside the image you get APFS semantics (4 KiB blocks, links, permissions).
  * Risks: (i) the image can be damaged if the USB connection drops during writes, so use UPS/safe-eject discipline and run `hdiutil compact` occasionally; (ii) it adds a small CPU overhead.
  * This is INFERRED from standard hdiutil behaviour; test it before committing.
* **C. Keep exFAT and write few, large files.** Write one WACZ per capture plus one `derived.tar.zst` per capture, about 3 files per capture, so waste is about 0.4 MB per capture.

Whichever option is chosen, **keep the job-queue SQLite and the working DuckDB on the internal SSD**, and copy Parquet snapshots to the archive volume nightly.

---

## 2. Tool comparison

### 2.1 Current versions and maintenance (VERIFIED via GitHub API `releases/latest` and repo metadata, 2026-12-09)

| Tool | Latest release | Last push | Stars | Notes |
|---|---|---|---|---|
| ArchiveBox | v0.9.77 (2026-10-27) | 2026-12-09 | 29.2k | Install docs point at a prerelease (`archivebox>=0.9.0rc0,<0.10`, `--prerelease explicit`); amd64 and arm64; macOS via brew, uv or Docker ([README](https://github.com/ArchiveBox/ArchiveBox)) |
| browsertrix-crawler | v1.15.5 (2026-12-09) | 2026-12-09 | 1.2k | Docker image `webrecorder/browsertrix-crawler` is published for **amd64 + arm64** ([Docker Hub tags](https://hub.docker.com/v2/repositories/webrecorder/browsertrix-crawler/tags?page_size=5)) |
| single-file-cli | v2.32.0 (2026-12-08) | 2026-12-08 | 1.7k | Install via npm, Deno, binaries or Docker ([README](https://github.com/gildas-lormeau/single-file-cli)) |
| monolith | v2.12.0 (2026-11-02) | 2026-12-08 | 15.6k | `brew install monolith`; output formats HTML, MHTML, WARC, WARCGZ ([README](https://github.com/Y2Z/monolith)) |
| pywb | v-2.11.1 (2026-11-14) | 2026-12-09 | 1.7k | Has a proxy mode ([docs](https://pywb.readthedocs.io/en/latest/manual/configuring.html)) |
| replayweb.page | v2.5.6 (2026-11-28) | 2026-12-08 | 1.0k | Client-side WACZ replay |
| wabac.js | v2.28.1 (2026-11-28) | 2026-12-09 | 130 | Replay engine behind replayweb.page |
| Scoop (Harvard LIL) | 0.7.0 (2026-09-25) | 2026-09-25 | 218 | Requires Node 22+ ([README](https://github.com/harvard-lil/scoop)) |
| Brozzler | v1.10.0 (2026-11-14) | 2026-12-06 | 828 | Needs RethinkDB and Chromium; designed to work with warcprox ([README](https://github.com/internetarchive/brozzler)) |
| warcio | v1.8.2 (2026-10-28) | 2026-10-28 | 488 | Python WARC library |
| py-wacz | v0.6.0 (2026-09-10) | 2026-10-13 | 65 | Python WACZ packager |
| Lighthouse | v13.7.0 (2026-12-02) | 2026-12-09 | 31.3k | "requires Node 22 (LTS) or later" ([README](https://github.com/GoogleChrome/lighthouse)) |
| playwright-python | v1.65.3 (2026-12-01) | 2026-12-08 | 15.2k | Native arm64 macOS |

### 2.2 Capability matrix

Legend: Y = yes, P = partial or needs custom work, N = no. A "V" marks cells I VERIFIED in docs; all other cells are INFERRED from general knowledge of the tool.

| Criterion | browsertrix-crawler | ArchiveBox 0.9 | Scoop | SingleFile CLI | monolith | Playwright + warcprox/warcio (custom) | Brozzler | wget --warc |
|---|---|---|---|---|---|---|---|---|
| Runs JS / renders SPA | Y (Chromium + behaviors) | P (Chrome for SingleFile, DOM, screenshot; **WARC comes from the wget clone, no JS**, V-README) | Y (Playwright Chromium) | Y (renders, then serializes) | P (no engine of its own; `-B` uses an installed browser, V) | Y | Y | N |
| Research-grade WARC (ISO 28500 / WARC 1.1) of browser traffic | **Y** | N for SPA (wget WARC misses XHR and dynamic chunks) | **Y** | N (one HTML file) | P (WARC output of the fetched resources, not browser traffic) | Y with warcprox; P if records are synthesized from Playwright interception (raw headers and transfer encoding lost) | Y (via warcprox) | Y, but static only |
| WACZ (spec 1.1.1) output | **Y** `--generateWACZ` (V) | N | **Y** default `wacz` (V) | N | N | P (py-wacz) | N | N |
| Re-executable offline replay (can run Lighthouse/axe on it later) | Y (pywb / replayweb.page) | P | Y | N (scripts stripped or frozen; INFERRED) | N with `-j`; P otherwise | Y | Y | P |
| Exclude video/audio | P: `--blockRules` URL regex only; **no MIME or size filter** (V) | P (turn off the media extractor) | P: `--capture-video-as-attachment` (default true, must be turned off), `--max-capture-size` default 200 MiB (V) | P | Y: `-r audio,video` (V) | **Y** (route interception by resource type, Content-Type and Content-Length) | P | P (`--reject`) |
| Per-capture size cap | Y: `--sizeLimit` per crawl, which is per capture if we run one crawl per app (V) | N | Y: `--max-capture-size` (V) | N | N | Y | P | Y (`--quota`) |
| Screenshots | Y: view, thumbnail, fullPage, fullPageFinal (V); desktop or `--mobileDevice` (V), one profile per crawl | Y: one 1440×900 PNG (V) | Y (default on, V) | N | N | Y (any viewport, any format) | Y | N |
| DOM snapshot / text | Y: `--domSnapshot`, `--text` (V) | Y: DOM dump and readability text (V) | Y: `--dom-snapshot` (V) | Y | Y | Y | P | N |
| HAR / network log | P (all traffic is in WARC/CDXJ; no HAR option found, V) | N | P (provenance summary) | N | N | **Y** (`record_har`) | P | N |
| Console / JS errors | Y: `--logging` js errors (V) | N | P | N | N | Y | P | N |
| Cookies set, third-party requests | From WARC (Set-Cookie and request records) | P | From WARC | N | N | Y (`context.cookies()`) | From WARC | P |
| Accessibility tree, computed styles, axe | P (custom behaviors) | N | N | N | N | **Y** (CDP `Accessibility.getFullAXTree`, `getComputedStyle`, axe-core injection) | N | N |
| Files per capture | ~1 WACZ (good on exFAT) | **many** (index, singlefile, wget tree, PDF, PNG, media …) | 1 WACZ | 1 | 1 | configurable | WARC | many |
| Apple Silicon | Docker arm64 image (V) | Y (V) | Y (Node) | Y | Y | Y | P (RethinkDB) | Y |
| Docker needed | **Yes** | No | No | No | No | No | No (RethinkDB) | No |

Notes:
* The WACZ spec stores WARC files uncompressed inside the ZIP. In its words, "Already compressed files MUST NOT be compressed again to allow for random access", and it requires `pages/pages.jsonl` and `datapackage.json` ([WACZ 1.1.1](https://specs.webrecorder.net/wacz/1.1.1/)).
* WARC 1.1 is ISO 28500:2017. The ISO page returned 403 to my fetch, so this is general knowledge, NOT VERIFIED this session.
* WACZ is a packaging convention around WARC, so research-grade compliance comes from the WARC inside it.

### 2.3 Verdicts

* **browsertrix-crawler: PRIMARY.** It has the best SPA fidelity, standard WACZ output, active maintenance (release dated today), and an arm64 image.
  * It now has **deduplication with a Redis dedup index and revisit records** ([Webrecorder blog, 2026-04-09](https://webrecorder.net/blog/2026-04-09-deduplication)). That is useful for recaptures.
  * Gaps: no MIME or size filter (use URL-regex `--blockRules` plus `--sizeLimit`), one device profile per crawl, and no HAR, accessibility tree or computed styles. The instrumentation pass fills those gaps.
* **Scoop: FALLBACK.** It needs no Docker (Node 22), is built for exactly our case ("robust single-page captures"), writes WACZ by default, and includes a provenance summary and certificate capture.
  * Turn off `--capture-video-as-attachment` (default true), which uses yt-dlp.
  * Its user base is smaller (218 stars, last release 2026-09). As a library it is easy to drive from a Node orchestrator.
* **ArchiveBox:** good for a "personal Wayback" GUI, wrong for this dataset.
  * The WARC comes from wget, which runs no JS, so for SPAs it holds an empty `<div id=root>` plus whatever static files wget found.
  * It writes many files per snapshot (bad on exFAT), uses SQLite for its index (bad on exFAT), and is still a 0.9 pre-release.
  * It is the tool the PI named, but the useful parts of the "ArchiveBox style" (rendered snapshot, screenshot, text, WARC) are all covered by browsertrix + WACZ in a more standard form.
* **SingleFile and monolith:** useful as a human-viewable `.html` side artifact (one file each), but not as the record. They also do not support faithful re-execution for Lighthouse.
  * Optional: generate a SingleFile HTML from the **replay** for quick viewing. Skip it if disk is tight.
* **Brozzler:** overkill here (RethinkDB, built for distributed crawling).
* **wget --warc:** unusable for SPAs.
* **Custom Playwright + warcprox:** maximum control, but we would own correctness of the WARC writing. Use Playwright only for **measurement**, not for archiving.

---

## 3. Recommended pipeline (primary)

```
seeds (Parquet: app_id, url, platform, source, first_seen)
   │
   ▼
[0] Liveness + change probe (Python httpx, 20–50 concurrent): GET index.html,
    hash it plus <script src>/<link href> list → skip recapture if unchanged
   │
   ▼
[1] ARCHIVE (browsertrix-crawler, Docker on OrbStack or colima, N=6–8 parallel containers,
    1 crawl = 1 app capture):
    --url <app> --scopeType prefix --pageLimit 5 --depth 1   (entry page plus a few same-origin routes)
    --generateWACZ --text final --screenshot view,fullPageFinal --logging stats,jserrors
    --blockAds --blockRules '<media regex>' --sizeLimit 31457280 (30 MB)
    --pageLoadTimeout 30 --behaviors autoscroll,autoplay(off),autofetch,siteSpecific --behaviorTimeout 20
    --timeLimit 180 --workers 1
   → captures/…/<capture_id>/capture.wacz + crawl log
   │
   ▼
[2] INSTRUMENT on replay (Python Playwright via pywb proxy mode, enable_content_rewrite:false,
    enable_banner:false; one pywb process per worker reading the capture's WACZ):
    profiles {desktop 1440×900, mobile 390×844 dpr3 + mobile UA}:
      viewport and full-page screenshots → WebP (q80; full page capped at 10,000 px height)
      rendered DOM (outerHTML), visible text, CDP full AX tree, axe-core results,
      computed-style sample (fonts, colours, radii, spacing of the top N elements → palette, typography),
      HAR (content omitted), console messages, cookies/localStorage, requests that missed the archive
   │
   ▼
[3] LIGHTHOUSE
    3a (whole corpus, on replay, 4–6 parallel): categories accessibility, best-practices, seo
    3b (performance, LIVE, strictly serial, fixed settings, stratified sample or the whole corpus over time)
    3c (optional) PageSpeed Insights API for performance on live sites at volume
   │
   ▼
[4] EXTRACT from WARC/CDXJ (pure Python, warcio, parallel): request list, third-party hosts,
    tracker classification (e.g. a Tracker Radar or Disconnect list), Set-Cookie,
    bytes by MIME, JS/CSS bundle hashes, frameworks (wappalyzer-style signatures), fonts, image list
   │
   ▼
[5] CATALOG: append Parquet rows (captures, pages, requests, screenshots, lighthouse, axe, styles…)
    → DuckDB views
```

Why archive first and measure on the replay (INFERRED, design rationale):

* **Reproducibility.** Every Phase-2 metric can be recomputed later from exactly the same bytes, even after the app is deleted. Vibe apps die quickly, and many `*.lovable.app` / `*.bolt.host` links in the existing DB already return nothing; see the zero-byte assets in §5.
* **Consistent conditions.** Measurements (axe, DOM, styles, a11y-tree, non-performance Lighthouse) do not depend on network noise, and the code can be iterated without re-hitting the live sites.
* **Built-in completeness check.** Requests the replay cannot serve are logged. Each capture gets a `replay_completeness` score, and captures below a threshold are flagged or recaptured.
* **Caveat.** Supabase and other backend API calls captured live may need fuzzy matching on replay. pywb and wabac handle common cases. Auth-gated apps will only show the login screen in both the live and the archived load; record that as a feature (`login_wall = true`).

### 3.1 Excluding video, audio and large media
* `--blockRules` with URL regex is VERIFIED to block by URL only. Example pattern:
  `\.(mp4|webm|mov|m4v|avi|mkv|mp3|wav|ogg|oga|flac|aac|m3u8|mpd|ts)(\?|$)`
  plus hosts such as `youtube\.com/embed`, `player\.vimeo\.com`, `stream\.mux\.com`, `videos\.pexels\.com`, `cdn\.coverr\.co`.
* Turn off the autoplay behavior so media is not requested.
* Use `--sizeLimit` as a hard per-capture cap (the crawl stops and keeps what it has). Mark these as `truncated = true`.
* Media served without an extension (rare in vibe apps) slips through. Detect it after the crawl from CDXJ MIME types, and if it is significant, re-pack the WACZ without those records (a py-wacz/warcio filter).
* Images and fonts are **kept**, per the PI. Stock photos hotlinked from Unsplash and Pexels at 1–3 MB each are the main size risk (INFERRED). Optional: rewrite `images.unsplash.com` requests to `w=1600`. That changes the archived object, so I advise against it. Rely on the cap instead.

### 3.2 Throughput estimates (INFERRED; benchmark on 500 seeds before committing)
* A browsertrix capture of one app (container start ~5 s, load, behaviors, up to 5 pages, screenshots, WACZ packaging) takes about 30–60 s wall time. With 6–8 containers on a 14-core / 64 GB M4 Pro, that is about **500–900 captures/hour**: 100k in ~5–8 days, 500k in ~4–6 weeks of continuous running.
* Docker on macOS runs a Linux arm64 VM (OrbStack or colima). Give it 10–12 cores and 24–32 GB RAM.
* The instrumentation pass (2 profiles, replay is local) takes about 15–25 s per capture. With 6 parallel workers that is ~900–1,400 per hour, and it can run concurrently with [1] if CPU allows. Otherwise run it at night.
* The bottleneck is CPU for Chromium, not network or disk. The HDD only sees about 5 MB × 900 per hour ≈ 1.3 MB/s of sequential writes.

---

## 4. Lighthouse at scale

What I VERIFIED in the [Lighthouse variability doc](https://github.com/GoogleChrome/lighthouse/blob/main/docs/variability.md):
* "DO NOT collect multiple Lighthouse reports at the same time on the same machine." Concurrent runs skew performance because of resource contention.
* "When it comes to Lighthouse runs, scaling horizontally is better than scaling vertically."
* Hardware: at least 2 dedicated cores (4 recommended) and 2 GB RAM (4–8 GB recommended).
* "The median Lighthouse score of 5 runs is twice as stable as 1 run."
* Simulated throttling mitigates local-network variability fully and resource contention partially. DevTools throttling does not mitigate contention.

From the [Lighthouse README](https://github.com/GoogleChrome/lighthouse): the CLI needs Node 22+ and has the flags `--only-categories`, `--throttling-method simulate|devtools|provided`, `--preset desktop|perf|experimental`, `--output json`, `--disable-full-page-screenshot` and `--max-wait-for-load`.

Design:
* **Pin everything.** Pin the Lighthouse version (13.7.0) and the Chrome-for-Testing version. Store `lighthouseVersion`, `userAgent`, `benchmarkIndex` and the config hash with every result. Never mix versions within an analysis without a version covariate.
* **3a. Non-performance categories (a11y, best-practices, SEO) on the replay, whole corpus.** These audits work on the DOM and network and are not timing-sensitive, so 4–6 parallel runs are acceptable (INFERRED). Use the mobile default plus `--preset desktop` if both form factors matter.
  * Exception: best-practices audits about HTTPS, console errors and CSP headers can differ on replay. Take those from the live crawl log and WARC headers instead (INFERRED).
  * At ~10–15 s per run with 5 in parallel, that is ~1,200–1,800 per hour, so 100k takes ~3 days.
* **3b. Performance on the live site, strictly serial, default mobile config, `--throttling-method simulate`.**
  * Run nothing else that uses much CPU on the machine meanwhile, or dedicate a second machine; horizontal scaling is the documented advice.
  * Use `--disable-full-page-screenshot` and keep the JSON. About 20–30 s per run gives ~120–180 per hour, ~3–4k per day: 100k in ~4 weeks of one run each, 500k in about 4–5 months. This is why it gets a **stratified sample**, e.g. 10–20k apps balanced by platform and time.
  * Take **3 runs (median)** for a 1–2k subsample to estimate measurement variance (5 runs per the doc for the variance study).
  * Validity: performance numbers from a **replay are not comparable** to live ones. Server timing, CDN behaviour and compression differ, so simulated throttling only partly corrects them (INFERRED). Report replay-based performance only as "bytes and request structure" metrics, which are better taken from the WARC anyway (total bytes, JS bytes, number of third parties). Sustainability proxies (e.g. bytes → CO2 via CO2.js) also come from the WARC.
* **3c. PageSpeed Insights API alternative for performance.**
  * Pros: Google's standardized hardware, no local CPU contention, and CrUX field data, which is likely absent for most low-traffic vibe apps.
  * Quota: widely reported as 25,000 queries/day and 400 per 100 s per key, but **I found no official Google page confirming it**. The [official get-started page](https://developers.google.com/speed/docs/insights/v5/get-started) does not state quotas; third-party sources disagree ([unlighthouse](https://unlighthouse.dev/learn-lighthouse/pagespeed-insights-api/rate-limits), [Google group thread](https://groups.google.com/g/pagespeed-insights-discuss/c/dB7hWmGAGsw)). Check the Cloud console quota page.
  * At 25k/day, 100k apps take ~4 days and 500k ~20 days.
  * Cons: Google chooses the Lighthouse version and it changes; live only; results reflect Google's location.
  * Recommendation: use PSI for whole-corpus perf coverage, local serial Lighthouse for the controlled, pinned-version subsample, and compare the two on an overlap of about 1k apps.

---

## 5. Empirical size and dedup probe (VERIFIED, my measurements 2026-12-09)

Method:
* Took 40 random `lovable.app`, `bolt.host` and `meku.app` URLs from the existing `New Scrapping/Combined.db`. It holds 1,310 Bolt-gallery, 192 Lovable, 304 Meku and 37 AI Studio rows.
* Fetched index.html, then every `<script src>` / `<link href>` .js and .css, uncompressed. Hashed with SHA-256.
* Raw data: `/private/tmp/claude-502/s/453446472139/scratchpad/untrusted/sizes/man.tsv`.

Results:
* 35 apps returned assets. One outlier, a bolt.new URL, returned the SPA's index.html fallback for 360 "asset" paths and was excluded.
* **Uncompressed JS+CSS per app (n=34):** min 199 KB, p25 1.06 MB, **median 1.17 MB**, p75 1.29 MB, max 1.65 MB.
* Wire sizes (compressed) on a separate sample: 81–584 KB.
* **Exact-hash cross-app dedup savings: 2.0%** (36.5 MB → 35.7 MB). The only identical files across apps were platform-injected scripts:
  * Meku `badge-v2.js` (6 KB) and `meku-analytics-v1.js` (18 KB), each in 22/22 Meku apps;
  * Lovable `__l5e/events.1851fa895e86309c.js` (30 KB), in 9/9 Lovable apps.
  * Every app's main `index-*.js` was unique, because Vite bundles vendor code (React, Radix, etc.) with app code into a content-hashed chunk.
* Several Lovable apps returned 0-byte assets or nothing at all, which shows link rot (live and dead apps are mixed).
* A useful side finding: **platform-injected scripts are detectable fingerprints** for platform attribution and for "hidden default" analysis. Meku injects its own analytics script into every app, which is a collateral value (privacy) in itself.

Dedup conclusion:
* Do **not** build a cross-app content-addressed blob store for Phase 1. The measured savings are ~2%, and WARC records are already gzipped per record.
* Larger savings, perhaps 10–30% (INFERRED, unmeasured), would need sub-file chunk dedup (restic/borg-style content-defined chunking) over WARC payloads, at the cost of complexity and replay compatibility. Not worth it at 100k.
* **Recapture dedup does matter.** A continuously scraped app is mostly unchanged between captures. Use (a) the change probe in step [0], skipping the recapture and writing only a "seen-unchanged" row, and/or (b) the browsertrix Redis dedup index, which writes revisit records ([Webrecorder blog](https://webrecorder.net/blog/2026-04-09-deduplication)). Caveat from the blog: replay of a deduplicated capture depends on the earlier WACZ still existing.

---

## 6. Storage budget

Per-capture estimate. JS/CSS is VERIFIED from the probe; everything else is INFERRED:

| Component | Typical | Notes |
|---|---|---|
| JS + CSS (gzip in WARC) | 0.3–0.5 MB | median 1.17 MB uncompressed, ×~0.3 for gzip |
| HTML, JSON/API responses | 0.05–0.2 MB | |
| Fonts (woff2, already compressed) | 0.1–0.4 MB | Google Fonts, Inter, etc. |
| Images (kept) | 0.5–3 MB | hotlinked stock photos dominate; the 30 MB cap catches outliers |
| browsertrix screenshots + text in WACZ | 0.3–0.8 MB | |
| **WACZ subtotal** | **~1.5–5 MB, plan 3 MB** | |
| Instrumentation: 4 WebP screenshots | 0.4–1.0 MB | full-page mobile can be tall; cap at 10k px |
| DOM, text, AX tree, axe, styles, HAR (zstd) | 0.1–0.3 MB | |
| Lighthouse JSON ×(1–3) (zstd, no full-page screenshot) | 0.1–0.3 MB | |
| **Total per capture** | **plan 5 MB (range 2.5–9)** | |
| exFAT slack if not using APFS (~12 files × 128 KiB) | +1.5 MB | avoided by the sparse bundle or APFS |

Budget against 2.7 TiB ≈ 2.97 TB usable; keep 10–15% free, so about **2.5 TB usable**:

| Scenario | Per capture | 100k apps | 500k apps |
|---|---|---|---|
| Plan (APFS) | 5 MB | **0.5 TB** (20%) | **2.5 TB** (100%, no headroom) |
| Plan on raw exFAT | 6.5 MB | 0.65 TB | 3.25 TB (**does not fit**) |
| Lean (10 MB cap, 2 screenshots, Lighthouse JSON trimmed to audits) | 3 MB | 0.3 TB | **1.5 TB** (60%) |
| Rich (pageLimit 10, 4 screenshots + SingleFile copy) | 9 MB | 0.9 TB | 4.5 TB (no) |
| Continuous recapture: 20k "live-tracked" apps × monthly × 12 months, ~30% changed, rest written as "unchanged" rows | 5 MB × 72k | +0.36 TB/yr | — |

Decision:
* **100k apps plus a year of continuous recapture fits comfortably** with the plan settings.
* **500k apps needs the lean profile on APFS, or a second dedicated drive.** Recommendation: budget a dedicated 8–12 TB research HDD (or a NAS) once past ~250k. The current drive is shared with Time Machine and personal data, and it is a single copy with no backup. A single-copy research archive is itself a risk, so keep at least one more copy of the WACZs, even on a cheap second disk.

---

## 7. Layout and data model

### 7.1 Directory layout (inside an APFS volume, e.g. `/Volumes/VibeArchive`)
```
/Volumes/VibeArchive/vibe/
  captures/
    platform=<lovable|bolt|v0|base44|…>/
      <app_id[0:2]>/<app_id>/
        <capture_ts>_<capture_id>/          # e.g. 20261209T153000Z_01JF…(ULID)
          capture.wacz                      # browsertrix output (authoritative)
          crawl.log.jsonl.zst               # browsertrix logs incl. JS errors
          shots/desktop_view.webp  desktop_full.webp  mobile_view.webp  mobile_full.webp
          derived/dom_desktop.html.zst  dom_mobile.html.zst  text.txt.zst
                  axtree.json.zst  axe.json.zst  styles.json.zst  har.json.zst
                  cookies.json  console.jsonl.zst
          lighthouse/replay_mobile.json.zst  replay_desktop.json.zst  live_perf_<n>.json.zst
          meta.json                         # capture manifest: versions, config hash, sha256 of every file
  catalog/                                  # Parquet "lake" (copy of the SSD working set)
    apps/  captures/  pages/  requests/  screenshots/  lighthouse/  axe/  styles/  probes/
       (each partitioned by platform= and capture_month=, ~100–500 MB files)
  config/  crawler-configs/<config_hash>.yaml, blockrules, seed snapshots
  manifests/ checksums-YYYYMM.sha256        # fixity
```
Identifiers:
* `app_id` = first 16 hex characters of sha256 of the normalized canonical URL (lowercase host, no trailing slash, no tracking query).
* `capture_id` = a ULID, which is time-sortable.
* The two-character fan-out keeps directories at a few thousand entries.

On raw exFAT (option C), pack `shots/`, `derived/` and `lighthouse/` into a single `derived.tar.zst`, giving 3 files per capture.

### 7.2 Catalog engine: **DuckDB over Parquet** (recommended)
* Analysts query Parquet with DuckDB, pandas, polars, R (arrow) or Spark with no server. The data is columnar and compressed, and partition pruning by platform and month works.
* DuckDB reads Parquet in place (`read_parquet('catalog/captures/**/*.parquet', hive_partitioning=true)`), so the archive is self-describing and portable. It also works if the drive is copied to a NAS or to cloud object storage.
* **Job and crawl state:** a SQLite database (WAL) on the **internal SSD**, e.g. `~/vibe-work/state.sqlite`, for queue, retries and leases. This is the OLTP part with a single writer per table. Every hour, export to Parquet and rsync to the archive volume.
* Do not put the live SQLite or DuckDB on exFAT; see §1.
* Postgres is unnecessary on one machine. Revisit it only if several machines or several human coders write labels concurrently. Even then, a small Postgres or Label Studio for **human coding**, exported to Parquet, is enough.

### 7.3 Core tables (Parquet)
* `apps(app_id, canonical_url, platform, platform_project_id, source, source_record_json, title, description, first_seen, last_seen, tracking_tier ['one-shot'|'continuous'])`
* `captures(capture_id, app_id, capture_ts, status ['ok','dead','login_wall','truncated','error'], http_status, final_url, redirect_chain, crawler='browsertrix-crawler', crawler_version, chrome_version, config_hash, pages_captured, wacz_path, wacz_bytes, wacz_sha256, truncated, replay_completeness, change_hash, prev_capture_id, unchanged_since)`
* `pages(capture_id, page_url, ts, title, text_len, dom_nodes, lang, ...)`
* `requests(capture_id, url, host, etld1, is_third_party, mime, status, bytes, sha256, from_cache_revisit, tracker_category)`, derived from CDXJ/WARC
* `cookies(capture_id, name, domain, is_third_party, expires_days, secure, httponly, samesite)`
* `screenshots(capture_id, profile, kind, path, w, h, bytes, phash)`, where phash is a perceptual hash for visual clustering and near-duplicate templates
* `lighthouse(capture_id, mode ['replay','live','psi'], form_factor, run_idx, lh_version, chrome_version, category scores, key audits (LCP, TBT, CLS, total-byte-weight, …), json_path)`
* `axe(capture_id, profile, rule_id, impact, n_nodes)`
* `styles(capture_id, profile, fonts[], palette[], primary_color, border_radius_mode, …)`, the input to the Phase-2 aesthetics work
* `fingerprints(capture_id, platform_scripts[], frameworks[], ui_libs[] (shadcn/radix/MUI…), backend (supabase/firebase), analytics[])`

### 7.4 Versioning and fixity
* **Captures are append-only.** Never overwrite. A new capture of the same app is a new `capture_id` that links `prev_capture_id`.
* A failed change probe or an unchanged hash writes a probe row (`probes` table), not a capture.
* `meta.json` records the sha256 of every file. Run a monthly fixity scan into `manifests/`.
* Pin tool versions (browsertrix image digest, Lighthouse, Chrome, axe-core) per `config_hash`, so cross-time comparisons can control for tool drift.

---

## 8. Scrape once vs continuously (storage-relevant part)
* **One-shot** (capture once, then occasionally re-check liveness): community galleries and showcases whose apps are mostly abandoned after creation. This covers the bulk of Lovable, Bolt, Meku, AI Studio and v0 community links. This is INFERRED; the actual decision belongs to the crawling-strategy research.
* **Continuous:** (a) **discovery** of new apps (gallery or community feeds, CT logs for `*.lovable.app`, `*.bolt.host` and similar), with weekly or daily seed harvesting; and (b) a **stratified panel** of perhaps 5–20k apps recaptured monthly to study drift and decay. Dedup via the change probe keeps the cost at roughly 30% of a full capture (INFERRED).
* Run liveness probes on everything quarterly. A probe is a few KB and lands in the `probes` table, which gives link-rot curves.

---

## 9. Setup steps on the Mac Mini (concrete)
1. Decide on the storage option (A, B or C in §1). For B, create the sparse bundle with the command shown there and test it with 1,000 captures.
2. `brew install orbstack` (or `colima` + `docker` CLI). Then `docker pull webrecorder/browsertrix-crawler:1.15.5` (arm64 image). Allocate 10–12 CPUs and 24–32 GB.
3. `brew install uv node@22`. Then `uv venv -p 3.12` and `uv pip install playwright warcio wacz pywb duckdb pyarrow httpx zstandard`, followed by `playwright install chromium`.
4. `npm i -g lighthouse@13.7.0`, and pin Chrome for Testing (`npx @puppeteer/browsers install chrome@<pinned>`).
5. Turn off Spotlight indexing on the archive volume (`mdutil -i off`) and Time Machine exclusion for the work directories. Run `caffeinate` during crawls.
6. Pilot on 500 seeds across platforms. Measure real per-capture size, sites per hour, replay completeness, and Lighthouse replay-vs-live agreement for the a11y and SEO categories. Then lock `config_hash` v1.

---

## 10. Risks and open questions
* **Ethics and ToS.** The apps are user-generated, public deployments. Use a polite crawl rate per platform host (wildcard subdomains share infrastructure), respect robots.txt where present, identify the crawler, honor takedowns (per-capture WACZ makes deletion easy), and consult the IRB about PII in apps (forms, people's names, uploaded photos).
* **Replay fidelity for backend-driven apps** (Supabase and Firebase reads). Measure it in the pilot. If it is low, run the instrumentation pass live, immediately after archiving, and store both.
* **Docker on macOS** adds a VM layer. If it is unstable, switch to the Scoop fallback (Node, native).
* **Lighthouse version drift and PSI quota uncertainty** (see §4).
* **A single-copy archive on a shared, USB-attached spinning disk.** Plan for a second copy.

## Sources
* https://github.com/ArchiveBox/ArchiveBox
* https://crawler.docs.browsertrix.com/user-guide/cli-options/
* https://crawler.docs.browsertrix.com/user-guide/outputs/
* https://hub.docker.com/v2/repositories/webrecorder/browsertrix-crawler/tags?page_size=5
* https://webrecorder.net/blog/2026-04-09-deduplication
* https://github.com/harvard-lil/scoop
* https://github.com/gildas-lormeau/single-file-cli
* https://github.com/Y2Z/monolith
* https://github.com/internetarchive/brozzler
* https://pywb.readthedocs.io/en/latest/manual/configuring.html
* https://specs.webrecorder.net/wacz/1.1.1/
* https://github.com/GoogleChrome/lighthouse
* https://github.com/GoogleChrome/lighthouse/blob/main/docs/variability.md
* https://developers.google.com/speed/docs/insights/v5/get-started
* https://unlighthouse.dev/learn-lighthouse/pagespeed-insights-api/rate-limits
* https://groups.google.com/g/pagespeed-insights-discuss/c/dB7hWmGAGsw
* https://community.adobe.com/bug-reports-674/p-export-as-catalog-fails-to-external-exfat-ssds-on-macos-tahoe-26-5-2-works-to-internal-apfs-ssd-1633779
* https://lists.osgeo.org/pipermail/qgis-developer/2020-May/061266.html
* https://sqlite.org/forum/forumpost/1d6752587a?t=c
* GitHub REST API `repos/<r>/releases/latest` and `repos/<r>` for the version table (queried 2026-12-09)
