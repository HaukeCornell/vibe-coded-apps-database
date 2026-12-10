# Phase 1 Plan: The Big Sloppy Dataset

*Draft 2026-12-09. Based on six research reports, each fact-checked by a second agent; corrected numbers are used below. The full reports are in [docs/phase1_research/](docs/phase1_research/).*

**Goal.** A large, replayable archive of deployed vibe-coded web apps. For each app we keep the rendered HTML, its assets and screenshots, but no video. Every capture is catalogued so that Phase 2 (value metrics) can run over it without recapturing anything.

---

## 0. Personal data in the repo (resolved 2026-12-09)

The Bolt gallery dumps (two JSON files at the root, plus the CSV, XLSX and DB under `New Scrapping/Bolt/`) contained `author_email` for about 1,300 projects. They came from a Supabase back-office table read with a public frontend key. On 2026-12-09:
- the files were removed from the whole git history and the rewrite was force-pushed;
- the files were re-added without `author_email`, with emails in other text fields masked;
- the scraper no longer stores the field.

**Still open:**
- Ask GitHub Support to purge cached views of the old commits.
- Anyone holding an older clone must re-clone.
- The Lovable files still contain user display names and photo URLs; consider hashing them.
- Never scrape that back-office table again.

---

## 1. What we can recover

| What | Finding |
|---|---|
| Unique URLs across all old files | 7,814 |
| …of which are deployed apps (capturable) | 2,242 |
| …still live today (weighted estimate) | **about 1,600** |
| Archived HTML or assets | **none** (452 empty `index.html` shells from Nov 2025) |
| Original prompts | **none** |
| Old discovery endpoints | Bolt Supabase gallery **dead**, Lovable community API **dead**, Replit gallery **gone**, v0 now needs a headless browser |
| Liveness by group | v0 100%, Meku 98%, Base44 90%, Lovable 85%, Bolt platform-hosted 95%, Bolt custom domains about 30%, Replit 52% |

**Verdict.** The old database is a seed list of about 1.6k apps, not a dataset. We capture those apps first, because they keep dying. Everything after that is new discovery.

**Still unaccounted for: the student's HDD.** When it is connected, we:
1. Copy it read-only and checksum every file.
2. Profile its contents and scan for personal data.
3. Deduplicate against `docs/phase1_research/recoup_urls.csv`.

---

## 2. Where the apps come from: one-time vs continuous

The big finding: **GitHub is the largest source.** The platforms write default README files into repos they export, and those READMEs work as near-certain fingerprints. Repos found this way come with source code and often a deploy URL.

**GitHub repo counts found by default-README phrases (2026-12-09):**

| Platform | Repos |
|---|---|
| Google AI Studio | 570k |
| Lovable | 321k |
| Figma Make | 43k |
| v0 | 24k |
| Base44 | 14k |
| Rocket | 4.7k |
| Dyad | 3.1k |

Only about 11% of fingerprinted repos have a reachable deployment (arXiv 2606.23130). Even so, that is tens of thousands of live apps.

**Sources and cadence:**

| Source | Mode | Cadence | Notes |
|---|---|---|---|
| Legacy repo lists, student HDD | **One-time** | now | Capture survivors immediately |
| HF `nyuuzyou/websim` (137k projects, includes HTML, CC0) | **One-time** | once | Ready-made; a different genre (websim) |
| GitHub README fingerprints (search sliced by `created:` date) | Backfill, then **continuous** | daily | Gives source code plus deploy URL |
| GH Archive / BigQuery | Backfill | monthly | Scalable version of the GitHub search |
| **v0 `sitemap-chats.xml`** (20k chats, prompt text included) | **Continuous** | daily | **Only prompt source at scale.** Turnover unknown, so diffing should start this week |
| websim sitemaps (22k) | Continuous | weekly | |
| Showcases (launched.lovable.dev, madewithlovable, madewithbolt, meku community), published entries only | Continuous | weekly | Popularity-biased, so kept as a separate stratum |
| Template sitemaps (Rocket, Base44, Meku, Readdy) | One-time | quarterly | Platform blank templates, needed for attribution |
| Wayback CDX (host lists for `*.lovable.app` etc.) | Backfill, then delta | monthly | Best host list; tens of thousands of Lovable hosts |
| Common Crawl | Per release | ~monthly | **List of URLs only.** Its HTML is the empty shell before JavaScript runs |
| Certificate Transparency | Continuous | real-time | **Custom domains only.** Platform subdomains sit behind wildcard certificates |
| Longitudinal panel (5–10k apps) | **Continuous** | monthly recapture | Platform-default drift and link-rot curves |

**Rule:** every newly discovered app is archived within 72 hours. Roughly 10–18% of apps go offline within a year.

**Sampling.**
- The discovery pool is the union of all channels, deduplicated by host. Each app records `found_via[]`, listing every channel that found it.
- The main sample is drawn uniformly at random from the non-gallery channels (GitHub, Wayback, Common Crawl), stratified by platform × quarter, with a cap per platform.
- Gallery and featured apps are a separate stratum.
- Template clones are kept, with a cluster ID. Unchanged defaults are themselves a finding.

**Control groups** (essential for any "vibe-coded apps are X" claim). Every control group goes through the identical pipeline:
1. Human-built apps from before November 2022 on the same hosts (`*.netlify.app`, `*.vercel.app`, `*.github.io`), taken from Wayback and GitHub. This follows the Guzsvinecz et al. 2026 recipe.
2. A sample of the Tranco top-1M list (sites ranked by popularity), plus HTTP Archive / Web Almanac for population context.
3. A raw-LLM baseline: WebSight / `harisec` sample.
4. **A controlled prompt audit:** the same ~50 prompts run through each builder. This is the cleanest way to attribute a default to a platform vs. the LLM.

---

## 3. Capture stack

**About "ArchiveBox style".** ArchiveBox itself is rejected. Its WARC archive comes from `wget`, which does not run JavaScript, and vibe-coded apps are React/Vite single-page apps that ship an empty `<div id="root">`. So an ArchiveBox capture would be empty. The same intent is met by a more research-grade standard:

- **Primary archiver: Webrecorder `browsertrix-crawler`** (v1.15.5, arm64 Docker image via OrbStack or colima).
  - Writes one **WACZ** per capture. WACZ is a standard zip format that wraps WARC (ISO 28500), the same record format the Internet Archive uses. The page can be replayed offline in replayweb.page or pywb.
  - Scope: the entry page plus up to 5 same-origin priority pages (pricing, signup or forms, about, privacy).
  - Block video and audio by URL pattern; cap each capture at 30 MB; turn ad blocking on.
- **Same session, live instrumentation (Playwright, Python 3.12).** These must be recorded live:
  - screenshots;
  - the rendered page structure (DOM) at desktop and mobile size;
  - the accessibility tree;
  - full serialisation of every form, with custom dropdowns opened;
  - a network log (HAR) and cookies/localStorage before any interaction;
  - console errors;
  - the cookie banner before and after dismissal;
  - a render with JavaScript turned off;
  - a **log of skipped media** (URL, MIME type, bytes), so page weight and CO₂ stay comparable to HTTP Archive.
- **Fallback archiver** if Docker is a no-go: Harvard LIL **Scoop** (Node 22), with video capture turned off.
- **Viewports:** desktop 1440×900 (this matches Impeccable and the Vibe Design Arena labels) and mobile 390×844. Screenshots are a lossless PNG of the visible viewport plus a full-page WebP.
- **Crawler identity:** a real Chrome user agent plus a lab contact token. We record the user agent, Accept-Language, timezone and vantage point for every capture.
- **Never:** submit forms, log in, call APIs or probe databases. We capture only what an anonymous browser sees.

**Lighthouse plan.** Lighthouse's own documentation says performance runs must not run in parallel on one machine.
- **Accessibility, best-practices and SEO:** every app, run against the replayed archive, 4–6 in parallel.
- **Performance:** run live and strictly one at a time, with Lighthouse and Chrome versions pinned. This covers a stratified 10–20k sample; 3–5 repeat runs on about 1–2k apps estimate the variance. The PageSpeed Insights API covers the rest of the corpus and is cross-checked against our runs on about 1k overlapping apps.
- **INP:** we report lab LCP, CLS and TBT only. INP cannot come from lab runs.

## 4. Storage and catalog

**Drive facts:**
- `/Volumes/LaCie` is **exFAT with 256 KiB clusters** on a spinning USB disk. It shares the physical disk with Time Machine and personal files.
- On this filesystem every small file wastes space.
- SQLite and DuckDB locking is unsafe on it.
- It is a **single copy**.

**Layout:**
```
/Volumes/<archive>/vibe-dataset/
  captures/platform=<p>/<app_id[:2]>/<app_id>/<ts>_<ulid>/
      capture.wacz  derived.tar.zst  meta.json   # ≤3 files per capture on exFAT
  catalog/  *.parquet   (hive-partitioned: apps, captures, pages, requests, cookies,
                         forms, screenshots, lighthouse, axe, fingerprints, probes)
  legacy/   (sealed, access-restricted copies of old dumps incl. the Bolt file)
  sources/  (raw discovery snapshots: sitemaps, GitHub search pages, CDX lists, robots.txt, ToS)
~/vibe-dataset-work/  (internal SSD: job queue SQLite, working DuckDB)
```

**IDs and tables:**
- `app_id` is the first 16 hex characters of sha256 of the normalised URL.
- Captures are append-only and linked by `prev_capture_id`.
- Recaptures of an unchanged app become probe rows, not new captures.
- Analysis is **DuckDB over Parquet**: one SQL query from pandas, polars or R, with no server.
- Every capture row carries a config hash and pinned tool versions.

**Size budget** (estimate; the pilot sets the real number). Plan on about 5 MB per capture. Deduplicating identical files across apps saves only about 2%, because each app's bundle is unique, so no shared blob store.

| Apps | Size | Fits on the LaCie? |
|---|---|---|
| 100k | ~0.5 TB | Yes |
| 500k | ~2.5 TB | No, without a second drive or a lean profile |

## 5. How Phase 2 will use this (preview)

| Value (lit review) | Phase 2 measures |
|---|---|
| Accessibility | axe-core plus IBM Equal Access (multiple engines), Lighthouse accessibility, compared against WebAIM Million and Almanac 2025 baselines |
| Sustainability | bytes by type from the WARC plus the skipped-media log, then CO2.js (Sustainable Web Design v4); requests; unused JS |
| Robustness | console errors, JS-off render, deep-link 404s, liveness over time, Lighthouse lab performance |
| Trust and privacy | trackers (DuckDuckGo Tracker Radar, EasyPrivacy), cookies set before consent, consent asymmetry, security headers (MDN Observatory), passive secret scan |
| Dark patterns | Gray et al. CHI'24 ontology (65 types) as the codebook; Mathur'19 text heuristics; the **students' Lumen rules** as seeds; AidUI/UIGuard as baselines; human gold set |
| Aesthetics and homogenisation | colourfulness and visual complexity (Reinecke'13, Hasler–Süsstrunk), fonts and palette, **Impeccable v-pinned** ("slop" tells as descriptive features), between-app similarity (PERMANOVA/PERMDISP) |
| Political and ethical defaults | form serialisation (binary gender, honorifics, name structure, US phone/ZIP/state, default country), locale, currency and units, `lang`/RTL, placeholder personas, stock-image sources, fabricated social proof, pricing defaults, analytics injected by the platform |
| LLM coding | LLM labels with pinned model and prompt, validated against a probability-sampled human gold set (Krippendorff α ≥ 0.8). Estimates use DSL or PPI, two statistical methods that combine LLM labels with the human gold set (Baumann et al. 2025: 100 human labels beat 100k LLM labels for controlling false positives) |

**The students' tools.**
- None of the three tools uses our dataset.
- None has validation or a LICENSE file.
- Slop-Detector is a re-implementation of **Impeccable** (pbakaus/impeccable, Apache-2.0, 62 deterministic rules), with a broken `--full` mode.
- slop-detector-backend is an AI-text and builder detector. Its AI-text part is circular for us, because every app in the dataset is AI-built by construction. Its stack fingerprints are useful.
- Lumen is 14 rule-based heuristics despite README claims of a trained model.

**Plan for the students' tools.** Use pinned Impeccable as the instrument. Port Lumen's rules and the backend's fingerprints, and validate them against human labels in this work. Credit the students as "student heuristic detectors, validated here". We need the students to add LICENSE files.

## 6. Ethics and legal (before scaling past the pilot)

- **IRB:** apply to Cornell IRB for a determination before crawling at scale.
- **Legal and permissions:** Lovable's terms of service forbid bots on "the Services". Get Cornell counsel's view, and email Lovable, Bolt, Vercel and Base44 to ask for permission.
- **Crawling:** respect robots.txt and crawl at a low rate.
- **Excluded content:** Claude and ChatGPT shared artifacts. Phishing pages are quarantined.
- **Secrets and personal data:** captures will contain secrets and personal data (Escape.tech found 400+ secrets in 5.6k apps). Scan before any sharing, and never publish which apps are vulnerable.
- **Tiered release:**

| Tier | Contents | Access |
|---|---|---|
| Public | Derived metrics | Open |
| Gated | Screenshots and HTML | Data use agreement |
| Internal | Raw WACZ | Lab only |

  A public takedown channel is set up before any release.

## 7. Roadmap

| Week | Work |
|---|---|
| 0 (now) | Fix the PII leak (done 2026-12-09). Ingest the student HDD read-only. Set up storage. Install the toolchain (uv / Python 3.12, node 22, OrbStack, Lighthouse). Start the **daily v0 sitemap diff** (URLs and metadata only) |
| 1 | Build the `vibecap` package: discovery adapters → frame → capture worker → derived Parquet. **Pilot on 500 seeds** (legacy survivors plus GitHub samples). Measure size, throughput and how completely captures replay. Lock capture config v1 |
| 2 | Capture all ~1.6k legacy survivors and blank platform templates. Run the GitHub backfill, Wayback host lists and websim import |
| 3–8 | Scale to about 100k vibe-coded apps plus 5–10k controls at roughly 500–900 captures/hour (estimate). Lighthouse accessibility runs for every app; the live performance sample runs one at a time |
| Ongoing | Daily and weekly discovery. Monthly panel recapture and liveness checks. Monthly integrity checks on stored files. Weekly copy to the second drive |

The prompt audit (same prompts through each builder) can run in parallel. It is a good undergraduate project.
