# What we can recover from `vibe-coded-apps-database`: inventory, liveness and scraper status

Date of analysis: 2026-12-09. Repo: `~/Documents/Github/vibe-coded-apps-database`. I read it and did not modify it.
Artifacts produced:
- `/private/tmp/claude-502/s/453446472139/scratchpad/recoup_urls.csv`: deduplicated union, 7,871 rows (platform, url) and 7,814 globally unique URLs.
- `/private/tmp/claude-502/s/453446472139/scratchpad/liveness_results.csv`: 454 sampled URLs with HTTP code, final URL and class.
- `/private/tmp/claude-502/s/453446472139/scratchpad/unify.py`, `live.py`, `classify.py`: the scripts that rebuild both CSVs.
- Unpacked `Combined.zip`: `/private/tmp/claude-502/s/453446472139/scratchpad/zipx/Combined/`.

Labels used below. **VERIFIED** means I saw it in a file or in a live response. **INFERRED** means it is my interpretation.

---

## 0. Main conclusion

The repo is a **seed list of URLs**. It is **not** an archive. Across all platforms it holds **about 7.8k unique URLs**. Of these, **2,242 are URLs of deployed apps** (a platform subdomain or a custom domain). The rest are:
- 1,964 v0 template pages
- 991 Bolt editor links
- 1,000 Jules PRs
- about 1,600 GitHub repos

**No original prompts exist anywhere.** The `original_prompt` column holds only GitHub repo descriptions. The single partial exception is the Jules PR bodies, which are agent-written task summaries. **No rendered HTML or assets were captured**, apart from 452 SPA "shell" `index.html` files in `New Scrapping/Combined.zip`. Those files contain an empty `<div id="root">` and no JS or CSS bundles, so they cannot be analysed as UIs.

The most useful thing to recover is the list of deployed URLs. Most of them still resolve today (see §3). **We should archive them immediately**, because link rot is real and differs by platform.

The original discovery endpoints for the two largest sources have broken since collection:
- The Bolt Supabase host no longer resolves, and `bolt.new/gallery` returns "Page not found".
- The Lovable community API now returns HTTP 405.

The Bolt JSON from 2026-02-19 is therefore probably the **last Bolt gallery snapshot anyone has**. Preserve it.

---

## 1. Every data file

### 1.1 SQLite databases (VERIFIED with `sqlite3`)

| File | Table(s) and rows | Platform | URL column and URL kind | Prompts? | Dates |
|---|---|---|---|---|---|
| `vibe_coded_apps.db` (2.7 MB) | `platforms` 11, `applications` 3,470, `github_repositories` 949, `repository_files` 90, `community_apps` 1,964, `ai_tools` 11, `application_ai_tools` 2,051, `scraping_jobs` 10, plus FTS5 index | v0 1,964 / Bolt 343 / Lovable 69 (API) + 214 (GitHub search) / "GitHub" 880 | `applications.url`. v0: `https://v0.app/community/<id>` (platform page; it now redirects to `/templates/<id>`). Bolt: mostly `bolt.new/~/sb1-*` (editor link), some custom domains. Lovable: `*.lovable.app`. GitHub: repo URLs. `community_apps.live_demo_url`, `thumbnail_url` and `author` are **all NULL**. | `original_prompt` is filled for 99 rows, but it is only the GitHub repo description (e.g. "simple-todo - Built with Lovable"). **No real prompts.** | Collected 2025-09-17/18. `created_at` is the insert time, except for Lovable(GitHub), which uses the repo date. |
| `New Scrapping/Combined.db` | `Combined` 1,844 (Sr, name, Title, Link, Description, 9 empty "Unnamed" cols, Total Projects) | Bolt 1,310 / Meku 304 / Lovable 192 / AI Studio 37 / 1 blank | `Link`. Mixed: deployed apps and bolt.new editor links. | no | ~Oct 2025 |
| `New Scrapping/Bolt/bolt_gallery_projects_20251006_092520.db` | 1,310 rows (1,290 distinct ids). Columns from the flattened JSON: id, title, description, start_date, author, **author_email**, author_social, slug, published, status, project_url, project_preview, thumbnail_image, category_slugs, … | Bolt | `project_url` is the "main" URL: 84% `bolt.new/~/…` editor links, the rest custom domains or netlify/bolt.host. `project_preview` is usually the **deployed** URL (netlify.app, bolt.host, vercel.app, custom). | no (description is a user-written gallery blurb) | start_date 2025-06-24 … 2025-10-05 |
| `New Scrapping/Github_Jules/jules_github_prs_20251006_092113.db` | 1,000 PRs: id, number, title, **body**, state, created/updated/closed/merged, html_url, repository_full_name, author | Jules (google-labs-jules[bot]) | `html_url` (GitHub PR) | `body` is an agent-written PR description, not the user prompt | PR created 2025-10-04 … 10-06; 373 distinct repos |
| `New Scrapping/Lovable/lovable_community_projects_20251001_193609.db` | 196 rows: id, workspace_id, title, created_at, user_display_name, user_photo_url, url, latest_screenshot_url, status, visibility, featured, edit_count, user_message_count, remix_count | Lovable | `url` (`*.lovable.app` deployed app). `latest_screenshot_url` is a screenshot on R2. | no (only `user_message_count`) | created up to 2025-09-23 |
| `New Scrapping/Meku.Dev/Meku.DEV.db` | 399 rows (Sr, name, Title, Link, Description), many blank | Meku | `Link` = `*.meku.app` (deployed) | no | Oct 2025 (README) |
| `New Scrapping/Meku.Dev/Meku_1.db` | 94 rows (Sr, Name, Title, Link) | Meku | `*.meku.app` | no | Oct 2025 |
| `New Scrapping/Base44/Base44.db` | 302 rows (Sr, name, Title, Link) | Base44 | `*.base44.app`, sometimes wrapped as `…/login?from_url=…&app_id=…`. I unwrapped these during normalisation. | no | Oct 2025 |
| `New Scrapping/replit/replit.db` | 59 rows (Sr, Name, Title, Link) | Replit | 24 `*.replit.app` + 35 custom domains | no | Oct 2025 |
| `New Scrapping/Google AI Studio/ai_studio (1).db` | 37 rows (id, name, url, title, description, tech stack) | Google AI Studio | `https://ai.studio/apps/bundled/<slug>`. These are **Google's own bundled showcase apps**, not user-generated (INFERRED from the `/bundled/` path and the titles). They require Google sign-in. | no | Oct 2025 |

In every `New Scrapping/*` folder, the `.csv` and `.xlsx` files are the same data as the `.db` (the README says they were converted with `xlsx_csv_db.py`). The `hi` files are empty placeholders.

### 1.2 JSON (VERIFIED)

| File | Content | Rows | Platform / URL | Notes |
|---|---|---|---|---|
| `bolt_gallery_projects_20250918_112113.json` | Bolt gallery dump from Supabase `gallery_projects` | 1,230 | project_url / project_preview | status: 648 rejected, 359 approved, 223 pending |
| `bolt_gallery_projects_20260219_083435.json` (commit "scrape bolt") | Same endpoint, a later run | 1,323 (a superset of Sept; 93 new) | same | start_date up to 2025-10-15. The submission flow seems to have stopped around Oct 2025 (INFERRED). **This is probably the last snapshot.** |
| `lovable_community_projects_20250918_112055.json` / `_113335.json` | Lovable community API | 99 each (identical) | `url` *.lovable.app, `latest_screenshot_url` | created 2023-12 … 2025-06 |
| `docs/reference-data/lovable.json` | Raw API response | 144 | `url` | ends with `hasMore:false` |
| `docs/reference-data/v0.json` | List of v0 community URLs scraped with a browser JS snippet | 2,006 (1,964 unique) | `v0.app/community/<id>` | — |
| `docs/reference-data/{agents_md,claude,gemini_md}.json` | First page (30 items) of GitHub code search | 30 each | repo html_url | Total counts reported then: 6,712 / 7,500 / 1,200 |
| `github_code_search_results_20250918_104807.json` | GitHub code search `filename:AGENTS.md` | 1,000 files → 891 repos | repo URL | Mostly AI-*assisted* repos, not vibe-coded. The repo's own STATUS_UPDATE says so. |
| `tools/lovable_github_discovery_20250918_114327.json` / `_114642.json` | GitHub repo search ("Built with Lovable" in:readme, lovable.app in:readme, …) | 588 repos, 214 "likely Lovable"; 137 repos have a `homepage` (77 vercel.app, 24 lovable.app, …) | repo html_url + homepage | Repo created dates go back to 2016, so the matches are noisy. |
| `platform_expansion_report_*.json`, `platform_exploration_*.json`, `tools/advanced_platform_research_*.json`, `working-scrapers/{replit,stitch,figma_make,subframe}_projects_*.json`, `data/github_code_search_*095528.json`, `github_code_search_results_*103902.json` | Logs of failed exploration runs | **0 projects each** | — | Nothing to recover for Replit, Stitch, Figma Make or Subframe from the Sept 2025 work. |
| `export/*.json`, `exports/**/*.json` | Re-exports of `vibe_coded_apps.db` | — | — | Redundant. |

### 1.3 CSV / XLSX / other

- `export/*.csv`, `exports/**/*.csv`: DB exports (e.g. `applications.csv` has 2,051 rows from an older state; `applications_summary.csv` 3,256). Redundant with the DB.
- `Color_Pallete/combined.csv`: 1,844 rows (the same rows as `Combined.db`) plus `Color Palette (HEX/RGB)` and `Status`. 1,070 Success / 774 Failed. These are the first "values" features: dominant colour palettes from screenshots. The method is in `color_extractor.py` (not executed).
- `New Scrapping/Combined.zip`: 452 files (2.8 MB), saved 2025-11-17. They are **raw `index.html` shells only**. The median size is 1.4 KB. 323 files are under 2 KB (Meku shells referencing `cdn.static.run`), and 64 are ≥10 KB (Lovable shells with the lovable-badge and the `~flock.js` analytics script). There are no bundles and nothing was rendered. They are still mildly useful as a snapshot of the `<head>` (generator meta, trackers such as Lovable's analytics proxy) at that time.
- `New Scrapping/XLSX_CSV_DB.ipynb`, `xlsx_csv_db.py`, `platform_statistics.py`, `stats.sql`: conversion and stats helpers.
- **PII warning (VERIFIED):** the Bolt data contains `author_email` for 1,321 of 1,324 projects. The Lovable data contains `user_display_name` and `user_photo_url`. These must be stripped or hashed in any shared dataset.

---

## 2. Deduplicated union (`recoup_urls.csv`)

Normalisation:
- Force https, lowercase the host, strip `www.`, the trailing slash, the query and the fragment. Bolt editor URLs keep their query.
- Unwrap Base44 `login?from_url=`.
- Bolt contributes two rows per project when they differ: `project_url` and `project_preview`.
- Lovable(GitHub) also contributes each repo's `homepage`.

Raw rows: 20,776. After dedup there are 7,871 (platform, url) pairs and 7,814 globally unique URLs. 57 URLs occur under two platform labels, mostly Lovable vs Lovable(GitHub).

| Platform | Unique URLs | deployed_app | custom domain (deployed) | platform project page | GitHub repo | GitHub PR | other |
|---|---|---|---|---|---|---|---|
| Bolt | 2,206 | 534 (netlify/bolt.host/vercel) | 642 | 991 (`bolt.new/~/…`) | 3 | — | 36 (social links/junk, gallery page, webcontainer previews) |
| v0 | 1,964 | — | — | 1,964 | — | — | — |
| Jules | 1,000 | — | — | — | — | 1,000 | — |
| GitHub-AGENTS.md | 949 | — | — | — | 949 | — | — |
| Lovable(GitHub) | 721 | 108 | 21 | — | 588 | — | 4 |
| Meku | 392 | 392 | — | — | — | — | — |
| Base44 | 266 | 265 | 1 | — | — | — | — |
| Lovable (community API) | 220 | 203 | 17 | — | — | — | — |
| Replit | 59 | 24 | 35 | — | — | — | — |
| GoogleAIStudio | 37 | — | — | 37 | — | — | — |
| GitHub-CLAUDE.md | 30 | — | — | — | 30 | — | — |
| GitHub-GEMINI.md | 27 | — | — | — | 27 | — | — |
| **Total** | **7,871** | **1,526** | **716** | **2,992** | **1,597** | **1,000** | ~40 |

The counts are by app, not by URL:
- **Bolt:** 1,324 unique gallery projects. 1,276 of them have a non-bolt.new URL that should be a deployed app. Status breakdown: 359 approved, 316 pending, 648 rejected, 1 none. "Rejected" means not featured in the gallery; the apps are still vibe-coded (INFERRED).
- **Lovable:** about 220 community apps.
- **Meku:** about 392. **Base44:** about 266. **Replit:** 59.

`has_prompt` = 1 only for Jules (1,000), and only in the weak sense of PR bodies. **Prompt coverage for true vibe-coded apps is 0%.**

---

## 3. Liveness (link rot since Sept/Oct 2025)

Method: random sample (seed 42). Up to 40 per platform, with deployed-app kinds prioritised; Bolt was stratified 20 deployed / 10 custom / 10 editor. I used `curl -L --max-time 10`, a generic UA, 5 concurrent requests and GET, on 2026-12-09. I classified bodies by placeholder signatures that I saw in the responses:
- Lovable: "Project not found / Publish or update your Lovable project"
- Base44: `{"message":"App not found"}`
- Replit: "This app isn't live yet", "Application not found"
- Vercel: `DEPLOYMENT_NOT_FOUND`, `DEPLOYMENT_DISABLED` (402)
- Netlify: "Not Found – Request ID … site-not-found"
- Meku: "OOPS! Page Not Found"
- Bolt: "This page doesn't exist"
- GitHub: "Page not found · GitHub" or a bare "Not Found"
- Bolt editor links and AI Studio redirect to login, and are classed as login walls.

| Platform | n | alive | gone/placeholder | DNS dead/timeout | login wall | 401/403 | **alive %** |
|---|---|---|---|---|---|---|---|
| v0 (template pages) | 40 | 40 | 0 | 0 | 0 | 0 | **100%** (all `/community/` redirect to `/templates/`) |
| Meku | 40 | 39 | 1 | 0 | 0 | 0 | **98%** |
| Base44 | 40 | 36 | 3 | 0 | 1 | 0 | **90%** |
| GitHub-AGENTS.md repos | 40 | 36 | 4 | 0 | 0 | 0 | **90%** |
| Lovable (community) | 40 | 34 | 3 | 0 | 0 | 3 (401 "Unauthorized" = made private) | **85%** |
| Jules PRs | 40 | 31 | 9 | 0 | 0 | 0 | **78%** |
| GitHub-GEMINI.md | 27 | 20 | 7 | 0 | 0 | 0 | 74% |
| GitHub-CLAUDE.md | 30 | 22 | 8 | 0 | 0 | 0 | 73% |
| Lovable(GitHub) | 40 | 26 | 13 | 1 | 0 | 0 | **65%** (homepages 64%, repos 70%) |
| Bolt (overall) | 40 | 23 | 2 | 7 | 8 | 0 | 58% |
| — Bolt netlify/bolt.host/vercel | 20 | 19 | 1 | 0 | 0 | 0 | **95%** |
| — Bolt custom domains | 10 | 3 | 0 | 7 | 0 | 0 | **30%** (domains lapsed) |
| — Bolt `bolt.new/~/…` editor links | 10 | 1 | 1 | 0 | 8 | 0 | **10%** (login required) |
| Replit | 40 | 21 | 12 | 6 | 0 | 1 (Cloudflare) | **52%** |
| Google AI Studio | 37 | 0 | 0 | 0 | 37 | 0 | **0%** without a Google login |

Caveats:
1. "Alive" means the server returns a non-placeholder HTML shell. Most of these apps are client-rendered SPAs (VERIFIED: Meku and Lovable shells have an empty `#root`). An app could still render an error client-side, so the true alive rate is **somewhat lower**. A headless-browser pass is needed to confirm.
2. n=40 gives about ±15 pp 95% confidence intervals.
3. These are static snapshots. Platform-hosted subdomains (Meku, Base44, Lovable, Bolt's netlify/bolt.host) survive far better than custom domains (Bolt 30%, Replit custom ~50%) and Replit's own hosting (~54%).

Implications:
- Archive the platform-subdomain apps now.
- Expect roughly 1,900–2,000 of the 2,242 deployed URLs to still be capturable. This is INFERRED by applying the per-kind alive rates.
- Bolt editor links and AI Studio links are not archivable anonymously.

---

## 4. How each prior scraper discovered apps, and whether it still works

| Source | Discovery method (VERIFIED from code/docs) | Light test today (2026-12-09) | Still works? |
|---|---|---|---|
| **Bolt** (`working-scrapers/bolt_supabase_scraper.py`, `docs/reference-data/commands.md`) | PostgREST `GET https://ksyayehmkytbjiphildq.supabase.co/rest/v1/gallery_projects`, using the public anon JWT that bolt.new's frontend embedded. Paginated with `limit/offset` of 1,000. This is the Typeform-backed gallery submission table (thumbnails on api.typeform.com). | **The host does not resolve** (`curl: (6) Could not resolve host`; `dig` returns nothing). `https://bolt.new/gallery` returns **HTTP 404 "Page not found \| Bolt"**. The Bolt Gallery launched July 2025 ([AlternativeTo](https://alternativeto.net/news/2025/7/bolt-gallery-launches-to-feature-standout-projects-made-with-bolt)). | **Dead.** The 2026-02-19 JSON is the final snapshot. New Bolt discovery must use other channels: `*.bolt.host` enumeration via certificate transparency, search engines, GitHub "bolt.new" READMEs, or Netlify sites with the Bolt badge (INFERRED). |
| **Lovable** (`working-scrapers/lovable_scraper.py`) | `GET https://lovable-api.com/projects/community?limit=…&order_by=recent&cursor=…` with lovable.dev origin headers. Cursor pagination. | **HTTP 405, `allow: DELETE, PUT`**: the GET listing is gone. `lovable.dev/discover` redirects to `lovable.dev/templates` (200, 1.8 MB). Its static HTML contains **228 unique `*.lovable.app` links**. | API **dead**. The templates page is a possible replacement source, but those are templates, not user apps. Other routes: GitHub "lovable" READMEs and `*.lovable.app` certificate-transparency enumeration (INFERRED). |
| **v0** (`docs/reference-data/v0.json`, `todo-scrapers/v0_browser_scraper.py`) | A browser console snippet selecting `a[href^="/community/"]` while scrolling (manual). The Selenium version was blocked because Chrome was not installed. | `v0.app/community` redirects to `v0.app/templates` (200). Its static HTML shows 66 template IDs, so infinite scroll needs a headless browser. Each old `/community/<id>` redirects to `/templates/<id>` (40/40). The v0 docs describe the gallery at v0.app/templates ([v0 docs](https://v0.app/docs/templates)). | **Works**, but needs Playwright scrolling. Template pages mostly **do not embed a deployed demo URL** in static HTML (5/40 had a `*.vercel.app` link). Capturing the UI needs a rendered preview (INFERRED). |
| **Jules** (`working-scrapers/jules_pr_scraper.py`) | GitHub REST `search/issues` for PRs authored by `google-labs-jules[bot]`, per_page=100, without a token. Search caps at 1,000 results per query, which explains exactly 1,000 rows. | `GET api.github.com/search/issues?q=author:app/google-labs-jules+is:pr` returns **200, total_count = 328,606** (it was about 27k in Sept 2025 per the README). | **Works.** Date-sliced queries are needed to get past the 1,000 cap. This is agentic coding, not app generation, so it is low priority for a dataset of UI values. |
| **GitHub AGENTS/CLAUDE/GEMINI.md** (`todo-scrapers/github_enhanced_search.py`, `gh api search/code`) | GitHub code search `filename:AGENTS.md`, `claude extension:md filename:claude`, … | Unauthenticated code search returns **401 "Requires authentication"**. It works with a token (code search requires auth). | Works with `GITHUB_TOKEN`. Low relevance (AI-assisted code, not vibe-coded web apps). |
| **Lovable via GitHub** (`tools/discover_lovable_github.py`) | GitHub repo search: `"Built with Lovable" in:readme`, `lovable.app in:readme`, `"lovable.dev" in:readme`, … | `search/repositories?q=lovable.app+in:readme` returns **200, total_count = 86,019**. | **Works and is promising.** Lovable syncs projects to GitHub, so the repos give *source code* and sometimes a deployed homepage. This is the most scalable Lovable route (INFERRED). |
| **Meku / Base44 / Replit / AI Studio** (`New Scrapping/Readme`) | Octoparse 8 point-and-click extraction from public showcase pages, Oct 2025. No code in the repo. | `meku.dev/community` returns 200 but is client-rendered (0 `meku.app` links in static HTML), so it needs a headless browser. `base44.com/showcase` returns 404; the original Base44 listing URL is unknown. `replit.com/gallery` redirects to the homepage, so it is **gone**. `aistudio.google.com/apps` hits a Google sign-in wall. | Meku: re-scrapable with Playwright. Base44: source page unknown, needs rediscovery. Replit: the gallery is gone. AI Studio: login wall, and the content is Google's own demos, so drop it. |
| **Replit / Stitch / Figma Make / Subframe** (`working-scrapers/scrape_*.py`) | Guessed HTML/API endpoints on replit.com, stitch.withgoogle.com, figma.com/make, app.subframe.com | All saved outputs have **0 projects** | **Never worked.** Despite the folder name these are not "working scrapers". |

Note on the repo's own claims: README and FINAL_STATUS claim "complete coverage of all major platforms". That is not accurate. There are only about 2.4k platform items, mostly v0 template pages and Bolt editor links, with no HTML, no screenshots stored locally and no prompts.

---

## 5. Recommendations for Phase 1 (recovery-related)

1. **Seed the new crawl with `recoup_urls.csv`, filtered to `url_kind ∈ {deployed_app, deployed_app_custom_domain}`** (2,242 URLs). Run a full-fidelity capture (rendered DOM, assets, screenshot, WARC, no video) **now**. The Sept–Oct 2025 cohort is already 2–15% gone on platform subdomains and 50–70% gone on custom domains.
2. **Treat these files as irreplaceable snapshots** and copy them read-only into the HDD's `raw/legacy/` folder:
   - `bolt_gallery_projects_20260219_083435.json` (most complete Bolt dump; the source API is dead)
   - the Lovable JSON/DB files (the API is dead)
   - `Combined.zip` (the head metadata from Nov 2025)
   - `Color_Pallete/combined.csv` (first value features)
3. **Hash or drop the PII** before sharing: Bolt `author_email`/`author`, Lovable `user_display_name`/`user_photo_url`.
4. **Do not count** these as vibe-coded *apps*:
   - Jules PRs and AGENTS/CLAUDE/GEMINI.md repos: keep them as a separate "AI-assisted code" stratum, if at all.
   - AI Studio bundled apps (Google demos behind a login).
   - Bolt editor links (login wall), unless a deployed preview exists.
5. **Continuous scraping candidates** (from what still works):
   - GitHub repo search for Lovable, Bolt and v0 README markers (86k hits for `lovable.app in:readme`)
   - v0 templates via Playwright
   - Meku community via Playwright
   - Lovable templates page
   - Certificate-transparency enumeration of `*.lovable.app`, `*.bolt.host`, `*.meku.app`, `*.base44.app`, `*.replit.app` (INFERRED; not tested here)

   One-shot candidates: the recovered legacy URLs. Their sources are frozen or dead.
6. Prompts must come from new sources, because none exist in the legacy data. Options include v0 templates (chat/code may be visible after rendering; INFERRED, not verified), GitHub repos with Lovable/Bolt prompt history in commit messages (INFERRED), or our own controlled prompt-to-app generation.
