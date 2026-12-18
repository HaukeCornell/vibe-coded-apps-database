# Decision log

A dated record of every methodological decision. Each entry gives the
rationale and the alternatives we rejected. Entries are append-only: to change
a decision, add a new entry that supersedes the old one and cite both IDs.
METHODS.md cites these IDs.

Format: **ID · date · status** (adopted / provisional / superseded by D-xxx).

---

## Archiving and capture

### D-001 · 2026-12-09 · adopted. Archive with browsertrix-crawler WACZ, not ArchiveBox
- **Decision:** Use Webrecorder `browsertrix-crawler` 1.15.5, with the image pinned by digest, to write one WACZ per capture.
- **Rationale:**
  - ArchiveBox writes its WARC with `wget`, which does not run JavaScript.
  - Vibe-coded apps are React/Vite single-page apps that ship an empty `<div id="root">`, so a wget archive of one would be empty.
  - WACZ wraps WARC (ISO 28500), can be replayed offline (replayweb.page, pywb), and is the format web-archiving research expects.
- **Alternatives:**
  - ArchiveBox: rejected, because it does not render JavaScript.
  - SingleFile only: rejected, because the output is not a replayable WARC.
  - Harvard LIL Scoop: kept as the fallback (D-002).

### D-002 · 2026-12-09 · adopted. Scoop is the fallback archiver only
- **Decision:** Use Scoop (Node 22) only if Docker is unavailable.
- **Rationale:** It needs no Docker, but it captures less completely than browsertrix.
- **Alternatives:** None that render JavaScript and write WARC without a container.

### D-003 · 2026-12-09 · provisional. Storage
- **Decision:** For the pilot, store bulk data on an encrypted APFS sparsebundle on the LaCie drive. Keep mutable state (SQLite) on the internal SSD.
- **Rationale:** The LaCie is formatted exFAT with 256 KiB clusters. On that filesystem:
  - every small file wastes space;
  - SQLite and DuckDB locking is unsafe;
  - the drive is shared with Time Machine and personal files;
  - it would be our only copy.

  An APFS image inside it fixes the filesystem problems. Encryption protects captured personal data and secrets.
- **Alternatives:**
  - Raw exFAT: rejected.
  - Two dedicated 8–12 TB drives (archive plus backup): recommended before scaling; pending purchase.

### D-004 · 2026-12-09 · adopted. Two-visit capture
- **Decision:** Visit each app twice, seconds apart:
  1. browsertrix writes the archive (WACZ);
  2. Playwright then visits the same live URL for instrumentation: DOM at two viewports, accessibility tree, forms, HAR, cookies and storage, console, consent banner, JS-off render, and screenshots.
- **Rationale:**
  - Several measures must be taken live, before any interaction: cookies, console output, timings and the consent banner.
  - browsertrix's own behaviours cannot serialise forms or open custom dropdowns.
  - We state the two-visit design in the methods section.
- **Alternatives:**
  - Instrument inside browsertrix with custom behaviours: brittle, and it limits the instruments we can use.
  - Instrument the replayed archive: misses network and cookie behaviour.

### D-005 · 2026-12-09 · adopted. No video or audio; log every skipped media request
- **Decision:**
  - Block video and audio, including YouTube and Vimeo embeds, by URL pattern.
  - Log every blocked request with its URL, MIME type and size (from Content-Length if cheap) in `skipped_media.jsonl`.
- **Rationale:**
  - Video dominates storage but adds nothing to the planned measures.
  - The log lets us add the skipped bytes back, so page weight and CO₂ estimates stay comparable to HTTP Archive.
- **Alternatives:** Full capture: storage cost roughly 10× higher.

### D-006 · 2026-12-09 · adopted. No forms, no logins, no API or database probing
- **Decision:** Capture only what an anonymous browser sees without interacting with the page. The only exceptions:
  - opening custom dropdowns, to serialise their options;
  - dismissing a consent banner, to compare before and after.
- **Rationale:**
  - Ethics: we do not create records in other people's backends.
  - Legality.
  - Reproducibility.
- **Alternatives:** Interaction scripts: rejected for the pilot.

### D-007 · 2026-12-09 · adopted. Lighthouse performance runs one at a time; other categories in parallel
- **Decision:**
  - **Accessibility, best-practices and SEO:** run for every app, 4–6 runs in parallel. Plan to run them against the replayed archive. The pilot fallback runs live, and the run records which mode it used.
  - **Performance:** run live, strictly one at a time, on a stratified subsample, with 3–5 repeats on about 1–2k apps.
  - **INP:** not reported.
- **Rationale:**
  - Lighthouse's documentation warns that parallel runs on one machine distort performance results.
  - INP cannot be measured in a lab run.
- **Alternatives:** PageSpeed Insights API for the remaining apps, cross-checked against our runs on about 1k apps.

### D-013 · 2026-12-09 · adopted. Crawler identity and politeness
- **Discovery:**
  - User agent `CornellVibeDatasetResearch/0.1 (+contact URL)`.
  - Obey robots.txt; every robots.txt consulted is archived with the run.
  - At least 1 s between requests to the same host.
  - Back off on 429 and 5xx responses.
- **Capture:**
  - A real Chrome 145 user agent plus the research token.
  - Accept-Language en-US, timezone America/New_York, one recorded vantage point.
- **Rationale:** Lovable's badge script changes behaviour when `navigator.userAgent` contains "puppeteer". A bare bot user agent would therefore measure a page real users never see.
- **Alternatives:** A pure bot user agent, which would make the measurements invalid.

### D-014 · 2026-12-09 · adopted. Viewports
- **Decision:**
  - Desktop 1440×900, which matches Impeccable and the Vibe Design Arena labels.
  - Mobile 390×844.
  - Screenshots: a lossless PNG of the viewport plus a full-page WebP, capped at 16,000 px high.

### D-015 · 2026-12-09 · provisional. Capture scope and limits
- **Decision:**
  - Entry page plus up to 5 same-origin priority pages: pricing, sign-up or forms, about, privacy.
  - Limits: 30 MB, 180 s, 4 s settle time, a second DOM snapshot at 15 s.
- **Status:** To be locked as protocol v1 after the pilot.

## Discovery

### D-008 · 2026-12-09 · adopted. Legacy Bolt author e-mails are never used
- **Context:** The 2025–2026 Bolt gallery dumps contain `author_email` for 1,321 of 1,323 projects. They were read from a Supabase back-office table using a public front-end key.
- **Decision:**
  - Legacy files are sealed in `legacy/` with restricted access.
  - The pipeline takes only deploy URLs from them. Liveness is re-checked, and nothing is used for any personal field.
  - The public repository is to be made private and purged of these files.
- **Alternatives:** None that are acceptable.

### D-009 · 2026-12-09 · adopted. No back-office or private APIs; no use of exposed keys
- **Decision:**
  - A gallery is harvested only through what its public listing page itself loads anonymously.
  - Never query platform Supabase or Firebase tables with keys found in front-end code.
  - Never re-scrape the Bolt gallery table.
  - If a gallery is reachable only through such an API, skip it and record the skip in SOURCES.md.

### D-010 · 2026-12-09 · adopted. Certificate Transparency is not used for platform subdomains
- **Decision:** Do not use Certificate Transparency to find apps on platform subdomains.
- **Rationale:** lovable.app, base44.app, replit.app and others serve app subdomains under wildcard certificates. crt.sh and Cert Spotter therefore reveal almost no app hosts, and Cert Spotter refuses Public Suffix List domains outright.
- **Scope:** Certificate Transparency stays an option for custom domains only.

### D-011 · 2026-12-09 · adopted. Common Crawl gives URLs only
- **Decision:** Use Common Crawl only as a list of URLs, never for its HTML.
- **Rationale:** Common Crawl's WARC HTML is the empty shell served before JavaScript runs.

### D-012 · 2026-12-09 · adopted. App identity
- **Decision:** `app_id` is the first 16 hex characters of the SHA-256 of the app key:
  - normally the normalised origin;
  - on multi-tenant path hosts (websim, v0 chats, replit.com, Readdy, AI Studio), the full normalised URL.
- **Data model:**
  - Every sighting is kept in `discoveries`.
  - `apps` holds one row per app_id, with a `sources` list of every source that found it.

### D-020 · 2026-12-09 · adopted. Author handles are salted hashes; contact data is never stored
- **Decision:**
  - A public author handle is stored only as `author_hash` (salted SHA-256, 16 hex characters), which lets us study apps per author.
  - E-mail addresses, contact details and profile photos are never stored.

### D-021 · 2026-12-09 · adopted. Excluded content
- **Decision:**
  - Exclude Claude and ChatGPT shared artifacts and chat pages: they are not deployed apps.
  - Quarantine suspected phishing pages and exclude them from analysis.

### D-023 · 2026-12-09 · adopted. Analytics injected by platforms is a finding
- **Decision:** Record platform-injected tracking (Lovable `/__l5e/events`, Base44 visitor tracking, Meku analytics, the Bolt badge beacon) as data, not filter it out as noise.
- **Rationale:** It is a collateral default, which is exactly what the study measures.

## Sampling

### D-016 · 2026-12-09 · provisional. Pilot sample design (pilot-500)
- **Context:** On 2026-12-09 the PI asked that the pilot be sourced mainly from platform galleries.
- **Target:** 500 vibe-coded apps, with the design in `pipeline/samples/pilot-500.yaml`.
- **Quotas:**
  - galleries 60%: equal allocation across platforms, capped at 80 per platform;
  - legacy survivors 15%: proportional to platform;
  - GitHub-README repositories 15%: apps with effort ground truth first;
  - v0 chats with a deploy URL 10%.
- **Rules:**
  - **Stratum assignment:** each app belongs to exactly one family, in priority order: templates, controls, v0, GitHub, legacy, galleries. This keeps inclusion probabilities well defined. An app that fails a family's requirement is not passed down to the next family.
  - **Random draw:** within each substratum, rank apps by sha256(seed:app_id) and take the first n_h. This is simple random sampling that does not depend on database order.
  - **Weights:** N_h/n_h, relative to the discovered frame.
  - **Reallocation:** unfilled quota is redistributed deterministically (D'Hondt on the shares, ties broken by list order).
  - **Provenance:** the design file's SHA-256, the allocation and the member list are stored with the sample run.
- **Rationale:**
  - Galleries are the most reliable public source of *published* apps across many platforms.
  - The per-platform cap stops Lovable and Bolt from dominating.
  - The GitHub and v0 strata provide ground truth for build effort.
  - The legacy stratum rescues apps that are already dying.
- **Alternatives:** The Phase-2 main sample (uniform over non-gallery channels, stratified by platform × quarter, as in PHASE1_PLAN §2) is deferred until the Wayback and Common Crawl host lists exist. Gallery apps will remain a separate stratum there too.

### D-017 · 2026-12-09 · adopted. Templates and controls are extra strata
- **Decision:**
  - Every platform blank-template app found is captured, because it is the baseline for "default left unchanged" and for attributing apps to platforms.
  - About 50 control apps are drawn equally across control sources.
  - Neither group counts toward the 500.
- **Note:** Template clones in the main data keep a cluster ID; an unchanged default is itself a finding.

### D-024 · 2026-12-09 · adopted. Template family is capped, not take-all
- **Context:** Discovery found far more platform-made templates than expected: Rocket lists ~19.7k programmatically generated templates, Readdy ~580, Lovable 227 official templates.
- **Decision:** In `pilot-500.yaml` the `templates` family matches `template:*` sources plus `gallery:lovable_templates` and `gallery:readdy_templates`, draws n=60 equally across platforms, and does not count toward the 500. Platform-made items (`platform_made`, `is_official`) are analysed separately from user apps. Base44 templates are user apps published as remixable templates and stay in the galleries family.
- **Amends:** D-017 ("every template captured"). Blank starter projects per platform are still captured in full, as ad-hoc captures, because they are the baseline for template similarity.

### D-018 · 2026-12-09 · adopted. Comparison groups
- **Decision:** Every comparison group goes through the identical pipeline. The groups are:
  - human-built apps from before November 2022 on the same generic hosts, from Wayback and GitHub (following Guzsvinecz et al. 2026);
  - a sample of the Tranco top-1M list;
  - a raw-LLM baseline (WebSight / harisec);
  - a controlled prompt audit: the same ~50 prompts run through each builder.

## Build effort

### D-EFF-1 · 2026-12-09 · adopted (pre-registered). Effort bins
- **Decision:** Bin apps by the number of user prompts or edits:
  - **one/few-shot:** ≤ 3
  - **moderate:** 4–20
  - **complex:** > 20
- **Pre-registration:** Fixed before any effort data was looked at. The `effort_bin()` macro in the catalog views implements these thresholds.
- **Rationale:** "Few-shot" in practice means one prompt plus a couple of fixes. Above about 20 turns, apps typically carry custom content, routes and a backend.

### D-EFF-2 · 2026-12-09 · adopted. Ground-truth sources
- **Sources:**
  - v0 public chats: `n_user_prompts` and the first prompt text.
  - GitHub repositories synced by a platform: `n_bot_commits` (Lovable sync commits ≈ prompts or edits; **must be verified empirically** on repositories whose history we can check), `n_human_commits` and `repo_active_days`.
  - Gallery remix and template provenance: `is_remix_of`.
- **Storage:** Adapters store these under the `EFFORT_META_KEYS` keys.

### D-EFF-3 · 2026-12-09 · adopted. Proxy calibration and validation
- **Decision:**
  - Proxy features computed from each capture (routes, JS bytes, DOM, words, sections, forms, backend/auth, unchanged defaults, custom domain, similarity to the blank template) are calibrated against D-EFF-2 on the subset that has both.
  - The calibration is validated against a human-coded sample.
  - Calibrated effort is reported with uncertainty, never as a bare label.

## Instruments, ethics, process

### D-019 · 2026-12-09 · adopted. Students' detectors
- **Decision:**
  - Use a pinned version of Impeccable (Apache-2.0) as the aesthetics "slop" instrument.
  - Port Lumen's rules and slop-detector-backend's stack fingerprints, and validate them against human labels.
  - Credit the tools as "student heuristic detectors, validated here".
- **Condition:** The students must add LICENSE files first.

### D-022 · 2026-12-09 · adopted. Pilot only until IRB and platform contact
- **Decision:** Until a Cornell IRB determination and Cornell counsel's view are in hand, and Lovable, Bolt, Vercel and Base44 have been contacted, work is limited to discovery lists and the 500-app pilot.
- **Context:** Lovable's terms of service forbid bots on "the Services".

### D-025 · 2026-12-09 · adopted. Tiered release
- **Tiers:**
  - public: derived metrics;
  - under a data-use agreement: screenshots and HTML;
  - lab only: raw WACZ.
- **Before release:** set up a takedown channel and run a secret scan. We never publish which apps are vulnerable.

### D-026 · 2026-12-09 · adopted. Methods numbers are generated, never typed
- **Decision:**
  - Every pipeline command runs inside `provenance.run`, which records the parameters, counts, exclusion reasons, git commit and configuration hash.
  - `vibecap report methods` regenerates `generated/` and the marked numbers in METHODS.md.
- **Rationale:** Hand-copied numbers drift away from the data.

### D-027 · 2026-12-09 · adopted. Capture new discoveries quickly
- **Decision:** Aim to archive every newly discovered app within 72 hours.
- **Rationale:** About 10–18% of apps go offline within a year, and specific apps found in 2025 are already 404.

## Review amendments (2026-12-09, build-effort review; details in `pipeline/notes/review_effort.md`)

### D-028 · 2026-12-09 · adopted. v0 family matches only the chat sitemap
- **Context:** In `pilot-500.yaml` the `v0_chats` family matched `sources: ["*v0*"]`. That glob also matches `gallery:v0_templates`, so every v0 community template was assigned to the v0 family (10% quota) instead of the galleries family, contrary to D-016.
- **Decision:** The family matches `sources: ["sitemap:v0_chats"]` (pilot-500 and e2e-40). v0 community templates are sampled in the galleries family under platform `v0`.
- **Timing:** Changed before any pilot sample was drawn (the state DB had no `samples` rows on 2026-12-09).

### D-EFF-4 · 2026-12-09 · adopted. Prompt estimators, exclusions and what counts as ground truth
- **Amends D-EFF-2.** `n_bot_commits` is not binned directly: it overstates Lovable prompts 3–10×. The per-app prompt estimate (`effort_calibration.n_prompts_est`) is, in order: the source's `n_user_prompts`; Lovable `gh_n_lovable_edit_ids` if > 0; otherwise `gh_n_bot_commits_substantive` (platform-bot commits minus generic interim/sync/plan/visual-edit messages).
- **Not ground truth:** repositories with 0 platform-bot commits (exported code), and repositories whose only platform bots are Figma Make or Rocket (sync batches). Implemented in `sample.is_ground_truth` and the `effort_calibration` view.
- **v0 chats:** messages of type `message` that v0 sends for the user (timeout continuations; the canned "The preview tab crashed…"/"The preview is showing the following runtime errors" fix text) are auto messages, not prompts. On 8 random public chats this changed 3 counts (12→1, 2→1, 2→1).
- **Dates:** template/initialisation commits (placeholder dates such as 2025-01-01T00:00:00Z) are excluded from `first_commit_at` and `repo_active_days`; this had inflated the span to ~707 days in 3 of 10 sampled Lovable repos.
- **Bins (D-EFF-1) unchanged.** The bins are applied to sources with different units (typed prompts on v0, agent edits on Lovable, file-writing turns on Dyad), so calibration and bin distributions are reported per source. D-EFF-1's rationale sentence "above about 20 turns, apps typically carry custom content, routes and a backend" is a hypothesis to be tested in calibration, not evidence for the cut-point. "Pre-registered" means recorded in this log before analysis; it is not an external registration.

### D-029 · 2026-12-09 · adopted (PI). Figma Make community uses a browser user agent
- **Context:** Figma's WAF rejects non-browser user agents on the community listing (`gallery:figma_make_community`; see `pipeline/notes/galleries_b.md`).
- **Decision:** The PI approved fetching the public Figma Make community listing with a browser user agent. Rate limits, robots.txt and public-content-only rules are unchanged, and no login is used. The adapter stays enabled (`FIGMA_ENABLED = True`).
- **Still open:** `gallery:anything_showcase` (headless browser past a Vercel bot checkpoint) has not been decided and is excluded from the pilot discovery.

### D-030 · 2026-12-09 · adopted. Browsing gallery stays local
- **Decision:** `vibecap gallery` builds a static browsing page on the encrypted archive volume. Its server listens on localhost only, and archived HTML is served sandboxed (no script execution, no live requests).
- **Release:** The gallery contains screenshots and HTML, so it falls in the data-use-agreement tier (D-025) and is not published.

### D-031 · 2026-12-09 · adopted (PI). Balance platforms; GitHub only for effort ground truth
- **Supersedes** the family split of D-016 (galleries 60%, legacy 15%, GitHub 15%, v0 chats 10%).
- **Decision:** The pilot has two counted families. One is `platforms` (90%): galleries, sitemaps and legacy apps in one pool, stratified by platform, equal allocation, capped at 60 per platform. The other is `effort_ground_truth` (10%): GitHub-found apps, and only those with build-effort ground truth, equal across platforms.
- **Rationale:** The PI wants platforms roughly balanced and not too many GitHub apps. GitHub-hosted apps over-represent developer users. Their value is effort calibration, which needs ground truth. The v0 chat family was always empty, because chats give no deploy URL.
- **Timing:** Changed before the pilot sample was drawn (production discovery still running).

### D-029 addendum · 2026-12-09 · PI. Anything gallery included
- The PI approved `gallery:anything_showcase`: a headless Chromium with our identifying UA, paced at 1 page per 3 s, past Vercel's bot checkpoint. It is included in the pilot discovery.

### D-032 · 2026-12-10 · adopted (PI). Inclusion criteria
- **Decision:** The dataset covers only vibe-coded, human-facing web front ends (`INCLUSION.md`, IC1–IC5).
  - Excluded: fully automated back-end services such as APIs, bots and agent servers, and non-web agent outputs such as slides, documents and media.
  - Games are included as their own artifact type.
  - Login-only apps and empty renders are counted as outcomes, not analysed.
- **Rationale:** Human values such as accessibility, privacy defaults, dark patterns and aesthetics can only be compared across artifacts that people see and use. Back-end services have no comparable surface.
- **Implementation:**
  - At capture, a non-HTML main document becomes `not_frontend`.
  - The catalog's `inclusion` view separates `analysable` apps from `empty_render`.
  - Phase 2 adds labels for artifact type and edge cases.
  - Each new source is checked against IC1–IC3 before admission.

### D-033 · 2026-12-10 · PI. Sources with anti-bot ToS clauses; browser access past JS challenges
- Manus, Rosebud and Spawn have terms of service that prohibit bots, but robots.txt allows the paths used. They are included on the same basis as Lovable (D-022: pilot scope until IRB and platform contact).
- YouWare and Genspark show a Cloudflare JavaScript challenge. The PI approved access with a normal browser, provided they meet the inclusion criteria first. Interactive CAPTCHAs are never solved.
- Blink stays excluded: it fails IC3, because its public pages lead only to owner-only previews.

### D-034 · 2026-12-10 · adopted. Community sources admitted under D-032
- **Admitted:** Hugging Face DeepSite (listing ~182k; captured by sampling) and AnyCoder; vibeapps.dev and vibcod.dev (weak claim basis); Devpost hackathons whose rules require a builder.
- **Excluded inside admitted sources:** adult Hugging Face spaces (HF NSFW tag or keyword hits) under IC5; AnyCoder apps that show only a stock Gradio/Streamlit interface.
- **Held:** IDE-agent builds (Vibe Jam, "vibe coding" Devpost events, AI-IDE hackathons) pending a PI decision on whether IC1 extends from hosted builders to coding agents.
- **Devpost ToS:** section 4 (2025-12-05) bans automated scraping while robots.txt allows everything. This is treated the same as D-033.

### D-035 · 2026-12-10 · adopted (PI). Coding-agent builds are a separate comparison group
- **Decision:** Apps built with coding agents in an IDE (Cursor, Claude Code, Codex, Kiro, Trae, ...) do not meet IC1, which requires a hosted builder. They are collected as a labelled comparison group, sample `ide-agents-1` (Vibe Jam, "vibe coding" Devpost events, AI-IDE hackathons; equal per source, up to 300).
- **Capture:** Only apps with a live web deployment are captured. They are shown in the gallery with an "IDE agent" tag.
- **Kept out of the main samples:** `pilot-500.yaml` has an uncounted `ide_agents_excluded` family with n 0, so a redraw cannot pull them into the platforms pool.

### D-036 · 2026-12-10 · adopted (PI). Sharing the gallery with named collaborators (amends D-030)
- **Access:** The gallery is reachable on the internet through Tailscale Funnel (HTTPS) at the Mac mini's ts.net name. Every path except the sign-in page and robots.txt requires a named account. Accounts are created with `vibecap gallery user add <name>`, one per person, and are only given to people covered by the IRB protocol and data-use terms.
- **Keeping agents out:** There is no anonymous access. robots.txt disallows everything, every response is marked `X-Robots-Tag: noindex`, and failed logins are throttled per IP. The server only serves `/gallery/` and `/captures/`, never the state DB, raw source dumps or logs. Archived HTML is sandboxed.
- **Downloads for people:** signed-in users can download per-app WACZ archives and files, and a zip of the Parquet catalog.
- **Accountability:** logins, downloads and replay opens are logged per account (`<WORK_ROOT>/logs/gallery_access.jsonl`). `vibecap gallery user remove` revokes access at once.
- **Not public:** this is still the data-use tier (D-025); a public release waits for the IRB determination and a takedown channel. Funnel is switched off with `tailscale funnel --https=443 off`.


### D-037 · 2026-12-10 · adopted (PI). Main sample of about 10,000 analysable apps
- **Decision:** The 950 analysable pilot apps are not enough for Phase 2. The PI set a target of about 10,000 analysable apps.
- **Design:** `samples/main-1.yaml` uses seed 20261209, the pilot's seed, so the pilot's platform draws are nested inside it and existing captures are reused.
  - 13,000 counted apps, which allows for the pilot's ~75% analysable yield. They are drawn equal per platform with a cap of about 1,036; small platforms are taken whole.
  - The effort-ground-truth family takes all 339 available apps.
  - 120 templates and all 196 human controls are added as uncounted families.
  - IDE-agent builds stay out (D-035).
- **Drawn:** 13,316 apps on 2026-12-10. Capture started the same day (`console/main1.sh`).
- **Follow-up:** platforms ending under about 750 analysable are topped up in `main-1b`. The human controls must grow to about 2,000–3,000 (PHASE2_PLAN.md section 4).

### D-038 · 2026-12-11 · adopted (PI). Phase 2 scope: between-platform comparisons, no human-built baseline, aesthetics included
- **RQ2** compares platforms with each other, with IDE-agent builds as one more group. It uses significance tests and effect sizes (PHASE2_PLAN.md section 5): omnibus tests, deviation-from-mean contrasts, pre-registered pairs and Holm/BH correction.
- **No human-built baseline in this run.** A matched baseline is too hard to get right. The 196 pre-ChatGPT controls remain as a descriptive reference only.
- **Aesthetics, taste and visual complexity are in scope** as descriptive defaults (palette, fonts, style tokens, complexity, homogenisation), not as quality rankings.
- **Google AI Studio has no public gallery.** Its GitHub exports with a deploy link are admitted as the AI Studio stratum. This is an exception to D-031's GitHub rule (GitHub apps need effort ground truth), because GitHub is the only public discovery channel for this platform.

### D-039 · 2026-12-13 · adopted (PI). Top-up `main-1b`; human validation coding kept
- `main-1` finished with 11,144 usable captures. Base44 (442) and Bolt (696) fell under about 750 usable, and Google AI Studio was missing.
- `samples/main-1b.yaml` uses the same seed. It mirrors the earlier families with n 0, so the Base44 (1,736) and Bolt (1,250) draws contain main-1's draws exactly. It also draws 1,036 of the 2,989 AI Studio GitHub exports that have a deploy link. About 1,950 apps are new. The analysis sample is main-1 ∪ main-1b.
- The Lighthouse performance pass for main-1 was paused at 1,926 apps so that it would not compete with the capture for CPU. It resumes after the main-1b capture (`console/main1b.sh`).
- The PI keeps human validation coding: about 300 apps, two coders.

### D-040 · 2026-12-14 · adopted (PI). Lighthouse performance recalibrated; core analysis v1; wrapped platforms; coding budget
- **Lighthouse performance** is not used for now. Reports use the default 4× CPU slowdown on a machine whose Lighthouse benchmark (`benchmarkIndex`) is 4,249, so Total Blocking Time is about 0 for almost every page. The full serial pass was stopped at about 1,900 apps. It will be redone with a calibrated multiplier on about 50 apps per platform.
- **Core analysis v1** (`vibecap analyze core`) covers only deterministic metrics: axe, Lighthouse accessibility, network, cookies, headers and DOM.
  - It runs on a fixed 30% exploration split (salted hash of app_id). The 70% confirmation split is kept for after pre-registration.
  - Groups need at least 60 apps in the split to be tested.
- **Wrapped platforms.** Rosebud, Spawn and Websim apps run in a cross-origin iframe inside the platform page. Page-level metrics describe the wrapper, so these platforms are shown but not tested until an inner-frame pass exists.
- **Trackers** come from the DuckDuckGo Tracker Radar list (sha256-pinned). Only tracking categories count; Google Fonts is reported separately.
- **One v0 URL** carries a `_vercel_share` token (a deployment-protection bypass). It is excluded from the analysis, under the rule against signed preview tokens.
- **Human validation coding** is capped at about two coder-days (PHASE2_PLAN.md section 6).

### D-041 · 2026-12-14 · adopted. Tracker matching follows the blocklist's own rules
- In feature version core-2, a request counted as a tracker whenever its domain was in a tracking category. But the list marks some domains `default: ignore`, which means they are only blocked when a specific URL rule matches. Examples are cloudflare.com (cdnjs), google.com and youtube.com. Under core-2, a plain CDN request to cdnjs.cloudflare.com therefore counted as a tracker, which put AnyCoder's tracker rate at 64% instead of 0%.
- Feature version core-3 applies the list's semantics:
  - a domain marked `default: block` counts unless an `ignore` rule matches the URL;
  - a domain marked `default: ignore` counts only when a blocking rule matches;
  - click-to-load rules (`block-ctl-*`) do not count.
- Effect on the exploration split: the tracker rate across tested apps fell from 21% to 11%. The Lovable–Bolt and Google AI Studio–Lovable contrasts keep their sign and significance.

### D-042 · 2026-12-16 · adopted. Regional pass failed; the Mac mini's exit node is never switched again
- **What happened.** The regional pass (2026-12-14) tried to switch the Mac mini's Tailscale exit node through nine Mullvad locations. No traffic ever left through Mullvad. When the script cleared the exit node at 12:23:45 EST, the machine lost its default route and was offline until it was rebooted on 2026-12-16 at 22:16 EST.
- **Data.** Eight regions were refused by the country check, so they have no data. The "New York" run passed only because home is also in the US; it used the home connection. It is kept as `us-direct-rep2`, a repeat of `us-direct`. There are no regional results.
- **Fix.** `vibecap geo run` now refuses a VPN region whose traffic leaves from the home address. The exit-node script is disabled.
- **Rule.** A future regional pass must tunnel only its own browser traffic, or run on another machine. The Mac mini's network settings are not changed.

### D-043 · 2026-12-17 · adopted (PI). Value profiles replace pairwise hypotheses
- **Why.** The PI wants to know which values each platform favours (for example performance, clean looks, flashy effects), shown as one table or figure. The 16 pairwise hypotheses did not answer that. They were withdrawn before the confirmation split was analysed.
- **Design.** Each platform gets a score per value: the chance that a random app from it has more of that value than one from another hosted builder (50 = typical). Values combine several measures with equal weight.
- **Hosting is shown separately.** Speed and security headers mostly reflect where an app is hosted.
- **New measure.** `effects.py` (effects-2) counts visual effects only if the CSS selector matches an element on the page. The first version also counted unused toast-notification CSS and a password-manager rule, and was discarded.
- **Clean look** is adjusted for the amount of visible text, because sparse pages otherwise score as clean (Spearman 0.59 between contour density and visible words).

### D-044 · 2026-12-17 · draft, awaiting the PI. A value tree comes before any further analysis
- **Why.** The PI wants every reported number tied to a value, through a norm, to concrete measures, following van de Poel's values hierarchy and Flanagan & Nissenbaum's Values at Play. This step is a key contribution of the paper.
- **Draft.** Eight values, 24 norms, in `docs/analysis/value_tree/value_tree.yaml`. Eleven norms are measured now, eight need a detector, and five need human coding.
- **Rules.** One home per measure; norms are reported, not averaged into a value score; aesthetic norms have no good or bad direction; new measures are screened on pooled rates only.
- **"China-safe services"** becomes the norm "Reachable from every country" under cosmopolitanism.

### D-045 · 2026-12-17 · adopted. Two first-version measures corrected
- **Failed requests and console errors** counted analytics beacons, aborted calls, third-party failures and requests our own crawler blocked. They are replaced by failures of the app's own server and uncaught script errors, on the desktop visit.
- **China-blocked services** no longer count Google Fonts (`fonts.googleapis.com`, `fonts.gstatic.com`). GreatFire lists them as not blocked (tested 2026-11-18), although other sources report unreliable access. To be checked from inside China.
- **Effect.** The Robustness and China-safe columns of the first value profiles are withdrawn. `core_v1` still reports the old measures.

### D-046 · 2026-12-17 · draft 2, awaiting the PI's final yes. Value tree revised after PI feedback
- **PI's direction.** Build on selected values from Friedman, Kahn & Borning; find the values the Web was founded on; separate universal access from usability; add ownership and property; replace honesty by transparency; consider informed consent.
- **Result.** Ten values, 37 norms: 15 measured now, 13 need a detector built or validated, 6 need human coding, 3 are read from platform terms.
- **Universality** (Berners-Lee 2010) replaces cosmopolitanism and takes in speed and basic devices.
- **Informed consent** is proposed as its own value, not as part of transparency, following Friedman's list.
- **Overall accessibility scores** are replaced by specific norms, so that no failure counts twice.
- **Google Fonts** loaded for the PI from China with the exit node off (2026-12-17). This supports leaving it out of the China measure (D-045); one network is only an indication.

### D-047 · 2026-12-17 · adopted (PI on values; measures still draft). Ten values agreed; measures labelled by how established they are
- **Agreed by the PI:** the ten values of draft 2, including informed consent as its own value. "Enough buttons" means easy to hit, and buttons and links that work.
- **Labels.** Each norm is marked established (a published tool used as published), adapted (an established definition applied by us), or new (our own measure or an LLM judgement, reported only after it agrees with human coding).
- **Added from data we already had:** zooming blocked, content loaded without HTTPS, uncompressed text, old image formats. "Wastes nothing it sends" is now measured.
- **Dark patterns** use the published classifier of Yada et al. (2022), checked by our coders, not a detector of our own.
- **UEEQ items rated by an LLM** form a new norm, "Feels fair to use", which counts only if it agrees with the coders' UEEQ ratings.


### D-048 · 2026-12-18 · draft, awaiting validation. Three detectors built; cookie counts; code export
- **Dark patterns.** Yada et al. publish code and data but no trained model. We retrained their best model (RoBERTa-large, their settings) on their data. In their 5-fold check, three folds reproduce their result (accuracy 0.970 to 0.972, AUC 0.995); two folds failed to train, a known instability of large models on small data (Mosbach et al. 2021), and trained with a second seed (0.964, 0.958; mean of five folds 0.967, AUC 0.995). The final model fits its training data at 0.996. **It does not transfer to our apps:** it flags 59% of apps, mostly prices, times and non-English text; about 10–15% of a sample of flagged English sentences are dark patterns. It is not used as a measure; it only shortlists sentences for the coders.
- **Controls that do nothing.** An offline click test on the archived copy: every request is answered from the WACZ or aborted, so no click reaches a live server. Up to 12 controls per app, drawn at random; a click counts as doing something if the URL, a tab, a dialog, the scroll position, the network or the DOM changed (changes that also happen without a click are discounted). Links to the page already shown, external links and covered controls are not clicked.
- **Click test fixed twice by checking screenshots, before any per-platform look.** v1 missed canvas games and discarded changes inside parents of moving regions (fixed in v2: screen diff, exact path rule). v2 pooled 17.4% dead, but an anchor check showed two errors in opposite directions: hover effects lift controls by 20–50 px, so a click at the pre-hover position missed working anchors (now located again just before the click); and a bare `#` placeholder jumping to the top counted as working through the screen diff (now a jump after a bare `#` is ignored, and the page reloads after any jump). Named anchors such as `#top` now count when they scroll. v3 is the version used; v2 outputs are kept as `*_v2.parquet`.
- **Says it is AI-made.** A visible badge or statement naming the builder. A bare "AI" counts only in explicit forms, because most other phrasings described the product, not how it was made.
- **Runs without the platform** is measured as fetching data or stored files from the builder's servers. Hosting on the builder's domain is not used, because it mostly reflects how we sampled.
- **Cookies.** "Asks before it tracks" now counts cookies set before any interaction, all and third-party separately, instead of a yes/no for third-party cookies.
- **Code export.** First reading of nine platforms' official docs. Base44's docs state that exported code still relies on Base44 to run.
- **Rule slip, disclosed.** A check script printed per-platform rates for the three new flags once. The detector rules were fixed before that, except one change made afterwards for validity (Meku's code CDN is hosting, not a backend). The printout was removed.

### D-049 · 2026-12-18 · draft. Replay leak fixed; value groups; Safety and Accountability added
- **Offline replays were not fully offline (found by review, confirmed).** The per-tool Playwright routes fulfilled archived 3xx responses, and the browser fetched the redirect target live, bypassing the route; WebSockets are never seen by context.route and connected live. Affected: dead-controls-3 and impeccable cdp-offline-1 (mostly public CDN files such as the Tailwind script, and realtime sockets; no form was ever submitted). Fix: one shared module, vibecap/replay.py (redirects resolved inside the archive, WebSockets mocked, Chromium behind a dead proxy with host resolution off). tools/replay_leak_test.py points the proxy at a counting listener: the old route leaked 3 connections on an app with archived redirects and a WebSocket test page; the new module leaked 0 on 21 apps. Click test rerun as dead-controls-4 (same verdicts as v3 on the 8 test apps), Impeccable as cdp-offline-2.
- **Comparison pilot stored e-mail addresses** in its text and DOM files (22 in 11 files). Masked; masking moved into the code.
- **Value groups (draft 5):** Access, Respect for the person, Trust and responsibility, Beyond the visitor, Style, by whose interest a value protects. Only for reading the figures; scores are never pooled within a group.
- **Safety and Accountability as values (draft 6)**, after Jakesch et al. 2022: "Protects data from attack" moves from Privacy to Safety; "Says who is responsible" moves from Transparency to Accountability (tier new -> adapted, DDG §5 as the standard). New norms: Ships no known-vulnerable code, Keeps secrets out of the browser (pooled only, never per app), Does no harm through its content (coders), Offers a way to report harm (host), Terms say who answers for the app (terms). Pilots were pooled only.

### D-050 · 2026-12-18 · draft. Sloppiness and craft from Impeccable; replay module completed
- **Impeccable 4.13.1 (engine 0.1.35)** attaches over CDP to the offline replay (vibecap.replay) at 1440x900. cdp-offline-2 replaces cdp-offline-1: only 19 of 2,328 apps changed, so the earlier leak barely mattered. The 60 browser rules come from the replay; marketing-buzzword and aphoristic-cadence come from the static engine on the capture-time DOM with invisible subtrees removed (two page states).
- **slop_rules** = distinct slop rules fired, minus gradient-text, which duplicates fx_gradient_text (agreement 0.987, kappa 0.96). dark-glow and ai-color-palette are kept (kappa 0.09–0.38 against the gradient flags). The overlap check is repeated each run. Categories after Hayatt's Slop-Detector (no licence, so only its category names are used). Explore, pooled: mean 2.03, median 2.
- **craft_rules** = distinct quality rules fired, minus rules that duplicate axe or console measures, broken images, DESIGN.md rules, and two style choices (hard offset shadow, organic clip-path). Mean 1.23; correlation with slop_rules 0.47.
- **Placement.** Sloppiness is descriptive (Aesthetics is a school of taste) and measures "Distinctive"; craft_rules measures "Well crafted". Both new, not yet validated: labeling/slop_rules_v2, 60 blind items, fired and not-fired matched on page height and findings band, pooled precision/recall only. imp_aborted counts aborted HTTP and EventSource requests; mocked WebSockets are not counted.
- **Replay module completed (vibecap/replay.py).** (1) A later non-redirect response replaces a stored redirect for the same URL: auth handshakes (Clerk, Streamlit) had looped; 13 explore entry pages now load. (2) Bodies over 32 MB are not served (a 153 MB model crashed the Playwright driver, which ends interception; 3 apps). (3) Requests a page starts while unloading (beacons, keepalive fetch) bypassed context.route; an init script now stops them. (4) Unarchived top-level navigations get a small 404 page instead of an abort, because media requests of the page being replaced escaped while Chromium loaded its error page. In every case the dead proxy had stopped the request, so nothing left the machine; the leak test now also covers unload beacons.
- **Reruns.** A scan of all explore WACZs found 16 apps affected by (1) and (2). The click test was rerun on these and on all 30 apps that had failed: 17,758 clicks, 24.0% dead (was 24.1%), 15 load errors left (unarchived entry pages). Impeccable was rerun on the same apps: slop_rules mean 2.03 unchanged.

### D-051 · 2026-12-18 · draft. Confirmation-split metrics
- Every per-capture metric tool takes `--split explore|confirm`. Confirm outputs go to `catalog/metrics_confirm/` with the same file names; `tools/run_split.py` runs all stages in dependency order and resumes. On the confirmation split, tools print and store no rate or statistic by platform.
- `--limit N` (tests) takes the first N capture_ids in a fixed hash order in every tool, needs a scratch output, and never shrinks an existing output. Resume stamps (.src) are written only when every row comes from the current tool version. run_split exits 3 and prints INCOMPLETE when a stage was refused or skipped.
- The confirm frame uses the preregistered group rule (at least 60 apps in the split, not wrapped), which adds Macaly (never explored).
- The analysis frame is now sorted by capture_id before the text-adjusted density is binned; ties had been binned in the database's unordered row order. On a rebuild of the explore frame, m2_adj changes in 935 apps and m4_adj in 1,169 (r = 0.9994 / 0.9995), "Clean and simple" moves by at most 0.18 points, and no platform changes between standing out and not. The explore frame is rebuilt only on request (PI's decision pending).

### D-052 · 2026-12-18 · draft. Human validation: swipe labeler
- A labeler at `/label/` in the signed-in gallery: one question per card, swipe yes/no/unsure, works offline (buffered items and an outbox on the phone), never shows the detector's verdict. Each item goes to 2 coders; items others have started come first, otherwise each coder gets their own seeded order.
- Leases last 24 h and are renewed only for items a phone is actively working on. The effective answer per coder and item is the latest by server arrival; a phone uploads oldest first, so a delayed offline upload cannot override a later answer from the same phone. Undo after upload stores a retract.
- Export is limited to accounts listed in `~/.config/vibearchive/label_admins` and refused when the file is missing.
- First tasks: `click_test` (100 clicks, 60 dead / 40 alive by the detector, one screenshot before and after, replayed offline) and `slop_rules_v2` (60 items). Agreement on click_test is reported separately for bare `#` links, where the "jump to top counts as No" rule copies the detector's definition, and for alive clicks whose only signals are off-screen.

### D-053 · 2026-12-18 · proposed. Human-made comparison samples
- (a) UIM's Tranco reference set (700 popular home pages, December 2026; metric values only). Vibe-coded medians sit at Tranco's 8th–18th percentile on m2, m4 and m15; capture settings differ, which probably overstates this. No recapture unless the PI approves.
- (b) Wayback 2019–21 home pages on free hosts, from an approximately equal-probability sample of CDX index pages, with design weights stored. The browser is offline (vibecap.replay backstop) and the tool fetches every request itself, with redirect hops host-checked, rate limited (at least 1 s, adaptive), counted and retried. A page whose document, stylesheet, script, or own images, fonts or fetches stayed throttled is incomplete: replayed again, never coded. CSS captured after 2021 is excluded. E-mail addresses are masked before storage and in the page before screenshots.
- Pilot (30 replays): 9 usable for visual measures under the final rule (14 before images and fonts counted). The 5 dropped pages held all shadow and hover cases, so dropping without replaying again biases towards plainer pages; no claim is made from the pilot. Not part of the confirmatory family (D-038).
