# Discovery sources for a large vibe-coded web app dataset (Phase 1)

Date: 2026-12-09. Author: research subagent. Scope: finding vibe-coded web apps at a scale of 50k to 500k+, fingerprinting them, and deciding which sources to harvest once and which to scrape continuously.

Labels: **VERIFIED** means I ran it or saw it during this session (probe files are in `/private/tmp/claude-502/s/453446472139/scratchpad/{ct,cc,probe,wb}`). **INFERRED** means reasoning or a secondary source I did not confirm myself. Every external claim has a URL.

---

## 0. TL;DR

1. **GitHub is the biggest and richest channel, and it was underused.** Platform default READMEs are near-perfect fingerprints, and they come with full source code, commit history and often a deploy URL in the repo `homepage` field. These are live GitHub repository-search counts (VERIFIED, unauthenticated `api.github.com/search/repositories`, 2026-12-09):
   - "Run and deploy your AI Studio app" (Google AI Studio): **570,015**
   - "Welcome to your Lovable project": **320,697**
   - "This is a code bundle for" + "figma.com/design" (Figma Make export): **42,719**
   - "Automatically synced with your v0" (v0): **24,197**
   - "Base44 App": **12,826**
   - "Built with Rocket.new": **4,721**
   - "Welcome to your Dyad app": **3,148**
   - "This app was created automatically by Base44": **1,158**

   One page of 100 recent repos per query had a `homepage` deploy URL 39 to 75% of the time, almost all `*.vercel.app` (VERIFIED). One caveat: only 1,639 "Welcome to your Lovable project" repos were created in Nov 2026, so Lovable's default README probably changed and the marker needs refreshing (INFERRED).
2. **Platform sitemaps are the next best "official" enumeration channel:**
   - `v0.app/sitemap-chats.xml`: 20,000 public chats, a rolling window with lastmod Jul to Dec 2026. Each chat page carries the user's **prompt text** (VERIFIED).
   - `websim.com/sitemaps/projects/{1..3}.xml`: 21,993 projects (VERIFIED).
   - `rocket.new/sitemap-templates.xml`: 19,697 template URLs (VERIFIED).
   - `base44.com/sitemap.xml`: ~1,332 template app/site pages (VERIFIED).
3. **Certificate Transparency is nearly useless for the big platforms** because they serve app subdomains from wildcard certs:
   - lovable.app: crt.sh returned 333 certs and 256 names, 149 of them wildcards (`*.<org>.lovable.app` style).
   - base44.app: 3 certs, one is `*.base44.app`.
   - replit.app: 3 certs.
   - bolt.host, figma.site, netlify.app, vercel.app: crt.sh returned 404/502 or timed out.
   - SSLMate Cert Spotter refuses these domains because they are on the Public Suffix List.

   All of this is VERIFIED. CT is only worth tailing (via certstream) for platforms that issue a certificate per site, and for custom domains.
4. **Common Crawl is thin and has a fatal flaw: no JavaScript rendering.**
   - CC-MAIN-2026-47 index page counts (VERIFIED): lovable.app 8, base44.app 3, replit.app 2, bolt.host 1, figma.site 1, netlify.app 82, vercel.app 38.
   - About 13k captures from part of the lovable.app index produced **2,089 unique hosts (1,593 with an HTTP 200 capture)** (VERIFIED).
   - The sampled Bolt, Lovable and AI Studio apps ship an empty `<div id="root"></div>` (VERIFIED), so CC WARC HTML does not contain the rendered content. Use CC for URL discovery only.
5. **The Wayback Machine CDX is a much better URL-discovery source than Common Crawl.** One query (`url=lovable.app&matchType=domain&from=2026&limit=50000`) returned 44,026 URLs from **4,912 unique lovable.app hosts** before it even got past the letter "b" (VERIFIED). Extrapolating, the 2026 Wayback index likely holds tens of thousands of lovable.app hosts (INFERRED). It was rate-limited and "Temporarily Offline" on repeated calls, so it needs polite, resumable crawling.
6. **Apps disappear quickly.** A Replit gallery app collected in Oct 2025 (`solar-system-viz.replit.app`) now returns 404. A v0 GitHub homepage (`aesthetic-website-interior.vercel.app`) returns 404 (VERIFIED). Snapshot each app the moment it is discovered, and keep re-discovering continuously.
7. **There are measurement traps for Phase 2:**
   - Lovable's badge script hides the badge when `navigator.userAgent.includes('puppeteer')` or when the page is in an iframe (VERIFIED in served HTML). Headless captures will look different from what real users see, so set a realistic user agent and record the setting.
   - Platforms inject their own analytics: Lovable `/__l5e/events.*.js`, Base44 `base44-analytics` / `base44-visitor-tracking`, `meku-analytics-v1.js`, Bolt `badge.js?s=<uuid>` (VERIFIED). This is itself a "collateral value" (a tracking default) to measure.

---

## 1. Existing assets in the lab repo (read only, VERIFIED)

`~/Documents/Github/vibe-coded-apps-database`:
- `vibe_coded_apps.db` holds about 3,256 apps (per FINAL_STATUS.md, Sep 2025): v0 1,964, Bolt 343, Lovable 69, plus GitHub "research" repos.
- `New Scrapping/*` holds Octoparse and API pulls from Oct 2025:
  - Base44: 302
  - Bolt gallery: 1,310
  - Lovable community: 196
  - Meku: 399 + 94
  - Replit gallery: 59
  - Google AI Studio gallery: 37
  - Jules PRs: 1,000
  - Combined: 1,844
- Scrapers and endpoints:
  - Lovable: `lovable-api.com/projects/community` (cursor pagination). It now returns **HTTP 405** to a plain GET, so the API changed (VERIFIED).
  - Bolt gallery: a Supabase REST table `ksyayehmkytbjiphildq.supabase.co/rest/v1/gallery_projects`, read with the public anon key. **Ethics flag:** the dump `bolt_gallery_projects_20260219_083435.json` (1,323 rows) includes `author_email` and *rejected/unpublished* submissions (`"published": false, "status": "rejected"`). That is an exposed back-office table, not a public gallery. Recommendation: keep only rows where `published=true`, drop emails, and do not re-scrape this table without IRB/ToS review.
- The total is about 2–5k gallery-sourced apps. These are popularity- and survivorship-biased, and they are links, not archives.

---

## 2. Per-platform map

Scale figures are company-reported unless noted. "Prompt?" asks whether the original prompt is publicly recoverable.

| Platform | Deploy domain(s) | Public gallery / enumeration | HTML / HTTP fingerprint | Prompt? | Scale signal |
|---|---|---|---|---|---|
| **Lovable** | `*.lovable.app` (PSL entry, VERIFIED); previews `*.lovableproject.com`, `id-preview-*--<uuid>.lovable.app`; custom domains carry DNS TXT `lovable_verification=` | Community/"Launched" (launched.lovable.dev, [AlternativeTo](https://alternativeto.net/news/2025/2/lovable-announces-lovable-launched--a-platform-for-lovable-apps-discovery)). Old `lovable-api.com/projects/community` now returns 405 (VERIFIED). lovable.dev sitemap lists only marketing and templates (250 template URLs in `sitemap/en.xml`, VERIFIED). Third party: "Made with Lovable" directory ([PH](https://www.producthunt.com/products/made-with-lovable)) | VERIFIED in served HTML: `<aside id="lovable-badge">` + `#lovable-badge-close`, `/__l5e/events.<hash>.js`, `/__l5e/assets-v1/<uuid>/...`, Cloudflare, `x-deployment-id`. From the webappanalyzer fork ([repo](https://github.com/enthec/webappanalyzer)): `meta[name=author]=lovable`, `/lovable-uploads/`, `LOV_SELECTOR_SCRIPT_VERSION`, cookie `lovable-preview-mode`. Source: `lovable-tagger` in package.json, README "Welcome to your Lovable project" | Not public. Chat lives in the editor; the GitHub repo has code and commits only | 70M projects; ~1–1.2M new projects/week ([Lovable 2-yr post](https://lovable.dev/blog/two-years-of-lovable), [TechCrunch Jun 2026](https://techcrunch.com/2026/06/09/lovable-says-it-has-hit-500m-in-annualized-revenue-with-1-million-new-projects-a-week/)). GitHub: 320,697 repos (VERIFIED) |
| **Bolt (StackBlitz)** | `*.bolt.host` (PSL, VERIFIED, served via Netlify Edge); older `*.netlify.app` | Gallery bolt.new/gallery backed by a Supabase table (see ethics flag). bolt.new sitemap has 2 URLs (VERIFIED) | VERIFIED: `<script async src="https://bolt.new/badge.js?s=<uuid>">`, header **`x-powered-by: Bolt.new`**, `x-nf-request-id`, robots.txt with Cloudflare "Content-Signal". Repos: `.bolt/` dir (`.bolt/prompt`, `.bolt/config.json`) (INFERRED from known template) | Partial: `.bolt/prompt` holds the system prompt, not the user prompt (INFERRED) | >1M sites deployed to Netlify in 5 months, ~6,600/day ([Netlify PR](https://www.netlify.com/press/bolt-netlify-1-million-ai-generated-websites)). GitHub "bolt.new" in README: 9,259 (VERIFIED) |
| **v0 (Vercel)** | `*.vercel.app` (often `v0-<slug>.vercel.app`), previews `*.vusercontent.net`, `v0.build` (PSL, VERIFIED) | **`v0.app/sitemap-chats.xml`: 20,000 public chat URLs** (rolling, lastmod 2026-07-12 → 2026-12-09, VERIFIED); `v0.app/community` | VERIFIED: `<meta name="generator" content="v0.dev">` on a v0 deploy plus `_next/static`. README "Automatically synced with your v0.app deployments" | **Yes.** The public chat HTML embeds user message previews (`unloadedLine.text`, 110 messages in the sample chat, VERIFIED). Pages are huge (45 MB sample), so fetch them selectively | GitHub: 24,197 repos (VERIFIED). 70/100 sampled repos had a `*.vercel.app` homepage |
| **Base44 (Wix)** | `*.base44.app` (PSL, wildcard cert, VERIFIED) | `base44.com/sitemap.xml`: 1,020 `/templates/apps` + 312 `/templates/websites` (VERIFIED); student scrape of 302 | VERIFIED: `base44-runtime-tailwind-cdn` (cdn.tailwindcss.com), `/api/frontend-config.js`, `base44-analytics`, `base44-visitor-tracking`, `base44-edit-badge`, headers `via: Caddy`, `x-render-origin-server: uvicorn`. Wappalyzer: `apple-mobile-web-app-title=base44`. Source: `@base44/sdk` | No | 2M+ users ([Claude case study](https://claude.com/customers/base44)), ~10M by Aug 2026 ([Sacra](https://sacra.com/c/base44/), estimate). GitHub "Base44 App": 12,826 |
| **Replit** | `*.replit.app` (PSL), `*.replit.dev` (dev), custom | replit.com gallery/templates; the student got 59 | VERIFIED (404 page only): `via: 1.1 google`, Replit fonts and `replit-deployments` strings. Live-app fingerprint not verified | No | No public deployment count found ([docs](https://docs.replit.com/llms.txt)). Churn: sampled gallery app now 404 |
| **Google AI Studio (Build)** | Shared at `ai.studio/apps/drive/<id>` (needs sign-in to run, INFERRED); deploy to Cloud Run `*.run.app`; exported repos often on `*.vercel.app` | In-product App Gallery ([docs](https://ai.google.dev/gemini-api/docs/aistudio-build-mode)); student pulled 37 | **No reliable HTML marker on deploys.** The sampled Vercel deploy is a plain Vite shell (VERIFIED). Use the README "Run and deploy your AI Studio app" and `@google/genai` import maps | Sometimes: README/metadata.json holds a description (INFERRED) | **570,015 GitHub repos** (VERIFIED), the largest single source |
| **Firebase Studio** | `*.web.app`, `*.firebaseapp.com`, `*.hosted.app` (App Hosting) | none | INFERRED: `.idx/` dir, `apphosting.yaml` in repos | No | unknown |
| **Figma Make / Sites** | `three-random-words.figma.site` (PSL, VERIFIED) ([Figma help](https://help.figma.com/hc/articles/31304586129559)); custom domains on paid plans | Figma Community "Make" files; figma.com robots disallows most crawling (VERIFIED) | Source export README "This is a code bundle for … figma.com/design" (42,719 repos, VERIFIED). The sampled deploy had no HTML marker | No | crt.sh for figma.site timed out (likely large) |
| **Google Stitch** | No hosting; exports HTML/Figma | stitch.withgoogle.com has no public gallery (robots empty) | n/a | n/a | Design artifacts only. Low priority |
| **Subframe** | No hosting (React components) | subframe.com sitemap is marketing only | n/a | n/a | Low priority |
| **Meku** | `*.meku.app`, assets on `cdn.meku.dev` | `meku.dev/sitemap.xml` (299 URLs, mostly templates, VERIFIED); student: 493 | VERIFIED: `<meta name="generator" content="Meku">`, `<meta name="author" content="Meku">`, `assets.meku.app/public/badge-v2.js`, `meku-analytics-v1.js` | No | small |
| **websim** | `websim.com/@user/slug` (+ legacy `*.on.websim.ai`) | **`websim.com/sitemaps/projects/1..3.xml`: 21,993 project URLs** (VERIFIED). HF dataset `nyuuzyou/websim`: **137,452 projects incl. generated HTML**, CC0 ([HF](https://huggingface.co/datasets/nyuuzyou/websim)) | Single-file HTML; prompt-centric | **Yes**, often the prompt or "URL" as prompt (HF dataset) | 137k in the 2024 snapshot |
| **same.new** | deploys to Netlify (INFERRED from [Netlify blog](https://www.netlify.com/blog/why-netlify-is-the-1-platform-for-ai-deployments/)) | robots has no sitemap (VERIFIED) | unknown | No | GitHub "same.new" README: 6,175 (noisy) |
| **Anything (ex create.xyz)** | `*.created.app` (Vercel NS, INFERRED from [whois](https://www.whois.com/whois/uphoold.created.app)). Note the phishing-like subdomains on it | anything.com sitemap is marketing only (VERIFIED) | unknown | No | "Built with Anything" README: 31 |
| **Tempo** | unknown (tempo.new) | sitemap marketing | `tempo-devtools` dependency (INFERRED; GitHub query returned 0) | No | small |
| **Claude artifacts** | `claude.ai/public/artifacts/<uuid>` (legacy `claude.site`) | No index. Some are indexed by Google ([TechCrunch Jul 2026](https://techcrunch.com/2026/07/27/psa-your-claude-shared-chats-and-artifacts-may-have-ended-up-on-google/)) | Rendered in a sandboxed iframe | Sometimes (shared chat) | Unknown. **Privacy-sensitive:** many shares were unintentional. Exclude or opt-in only |
| **ChatGPT canvas** | `chatgpt.com/share/...` (canvas share may need login; [OpenAI help](https://help.openai.com/en/articles/9930697-what-is-the-canvas-feature-in-chatgpt)) | none | n/a | n/a | Exclude (not enumerable; privacy) |
| **Rocket.new** | `*.builtwithrocket.new`, previews `rocketpreview.app` (PSL, VERIFIED) | **`rocket.new/sitemap-templates.xml`: 19,697 templates** (VERIFIED) | README "Built with Rocket.new" (4,721 repos) | Template text | medium |
| **Mocha** | `*.mocha.app`, `mochausercontent.com` (PSL, VERIFIED) | none found | unknown | No | unknown |
| **Dyad** | local app; deploys to Vercel/Netlify | none | README "Welcome to your Dyad app" (3,148 repos, VERIFIED) | No | small |
| **a0.dev** | mobile (Expo), not web | a0.dev sitemap | n/a | n/a | Out of scope (mobile) |
| **Vercel templates** | vercel.com/templates | sitemap | n/a | n/a | **Human-built CONTROL**, not vibe-coded |
| **Hostinger Horizons** | `<name>-<6digits>.hostingersite.com` ([changelog](https://www.hostinger.com/changelog/horizons-generates-context-aware-domain-names-for-projects)) | none | unknown (WordPress-hosting overlap: needs a Horizons marker) | No | unknown |
| **Readdy** | `*.readdy.site` / `publish.readdy.site` CNAME ([docs](https://docs.readdy.ai/features/publish)) | readdy.ai sitemap: 1,529 URLs, mostly SEO/templates (VERIFIED) | unknown | No | medium |
| **Floot** | `*.floot.app` ([Floot docs](https://floot.com/llms-full.txt)) | sitemap: docs only | "Made with Floot" README: 66 | No | small |
| **Emergent** | `*.emergent.host`, `preview.emergentagent.com`, `emergent.cloud` (PSL, VERIFIED) | app.emergent.sh sitemap minimal; Crawl-delay 1 | unknown | No | "Built with Emergent": 220 |

Notes:
- Many platforms registered their deploy suffix on the **Public Suffix List** (VERIFIED in the live PSL file). As a result, every app counts as its own "registrable domain" for Tranco, CrUX, Common Crawl and browsers. That makes host-level sampling clean, but it also means CT search services (Cert Spotter) refuse to search the suffix.
- Several platforms (AI Studio, Figma Make, Dyad, Lovable repos re-deployed to Vercel) produce **no HTML marker** once they are re-hosted. For those, **provenance must come from the GitHub repo**, not the page.

---

## 3. Mass-discovery channels (tested)

### (a) Certificate Transparency (VERIFIED)
- crt.sh `%.lovable.app`: 333 certs and 256 names, 149 wildcards (`*.99minutos.lovable.app`, `*.axa.lovable.app`, …). The wildcards appear to be per-enterprise-workspace certs, and ordinary apps are hidden.
- `%.base44.app`: 3 certs (`*.base44.app` plus one custom).
- `%.replit.app`: 3 certs (`*.staging.replit.app` etc.).
- bolt.host returned 404, figma.site timed out at 60 s with a 502, and netlify.app, vercel.app, lovableproject.com and websim.ai returned 502.
- SSLMate Cert Spotter answered `not_allowed_by_plan` for every PSL suffix. meku.app returned only `*.meku.app`.
- **Verdict:** CT is not useful for enumerating subdomain apps on these platforms. It is still useful for (i) **custom domains**, which are certified individually: match by CNAME/A target later, (ii) possibly figma.site/readdy.site/hostingersite.com if they issue per-site certs (unverified, crt.sh timed out), and (iii) a live tail via certstream ([certstream](https://certstream.calidog.io/)) or the MerkleMap tail ([merklemap-cli](https://github.com/barre/merklemap-cli), [docs](https://www.merklemap.com/documentation)). Other options: Censys (paid/academic), subdomain.center, SecurityTrails (paid).

### (b) Common Crawl (VERIFIED)
- The latest index is CC-MAIN-2026-47. `showNumPages` per domain: lovable.app 8, base44.app 3, replit.app 2, bolt.host 1, figma.site 1, v0.dev 1, lovableproject.com 1, netlify.app 82, vercel.app 38. websim.ai, created.app and same.dev timed out with 504s.
- The index server was badly overloaded (many 504s). Partial lovable.app retrieval gave 13,247 captures, **2,089 hosts, 1,593 with HTTP 200**. bolt.host gave only 7 captures (4 hosts).
- **Verdict:** this is a small, crawl-policy-biased sample, a few thousand hosts per release for the biggest platform. The WARC HTML is the pre-JS shell (`<div id="root"></div>`), so it is useless as a content archive for SPA apps. Use it per release (~monthly) as a cheap URL feed. Use the columnar index (Parquet on S3, queryable with DuckDB/Athena) rather than the overloaded CDX API (INFERRED best practice). CC's host-level web graph files are another way to list hosts (INFERRED).

### (b2) Internet Archive Wayback CDX (VERIFIED, not requested but strongest URL source)
- `cdx/search/cdx?url=lovable.app&matchType=domain&from=2026&collapse=urlkey&filter=statuscode:200&limit=50000` returned 44,026 URLs covering hosts a* and b* only: **4,912 hosts**.
- Wayback page counts: base44.app 84, replit.app 61, bolt.host 12, vercel.app 5,744, netlify.app 9,735.
- The service was intermittently "Temporarily Offline". Use resumeKey paging and a slow crawl rate.
- Some Wayback snapshots also give a historical rendered capture of dead apps (they need JS replay).

### (c) GitHub (VERIFIED counts; code search needs auth, which this sandbox lacked: `gh` not installed)
- Repository search with `in:readme` default-template phrases (see the TL;DR counts) **already gives >900k candidate repos**. Search caps results at 1,000 per query, so slice queries by `created:` day (or by `pushed:`) to enumerate them all. At 30 requests/min authenticated, Lovable alone at ~1,000/day of slices is a few hours.
- Code search (auth) on `"lovable-tagger" filename:package.json`, `"@base44/sdk"`, `path:.bolt`, `"v0.dev" generator`, and `componentTagger` adds precision.
- **GH Archive / BigQuery** (`githubarchive.day.*` CreateEvent/PushEvent): provides creation time and repo names. Pair it with `bigquery-public-data.github_repos` (a stale snapshot) for file contents. This is the scalable, rate-limit-free route (INFERRED).
- Value: full source code, commit-level AI authorship and deploy URLs (`homepage`). Studies already used this: arXiv 2606.23130 built a 9,041-app "VibeApps" corpus from GitHub fingerprints (Claude Code `.claude/`, Lovable `meta author=Lovable`) starting from 74,800 repos. Only 11% had reachable deployments, and the dataset is not released ([arXiv](https://arxiv.org/html/2606.23130v4)).

### (d) Existing datasets (VERIFIED via HF API)
- `nyuuzyou/websim`: 137,452 websim projects including generated HTML, CC0. The best ready-made one, but from 2024.
- `harisec/vibe-coded-web-apps`: 20,656 **synthetic** apps from OpenRouter LLMs. Useful as a "raw LLM" baseline, not platform output.
- `lmarena-ai/arena-webdev-preferences`: 6,390 webdev battles with prompts plus human preferences, CC-BY-4.0. Useful for **validated aesthetic preference labels**.
- `masternodedata1/lovable.dev` and `masternodedata1/app.base44.com`: unknown content, non-commercial license. Inspect before use.
- No Kaggle dataset was found (not searched deeply).

### (e) Social / web search
- Product Hunt (Lovable, Bolt, Base44 launches), Reddit r/lovable, r/boltnewbuilders, r/vibecoding, X searches for "lovable.app", HN "Show HN" with platform domains.
- These channels are low-volume and biased toward polished, marketed apps. Use them as one stratum, not the backbone.
- Google/Bing `site:lovable.app` and similar queries are a cheap supplementary feed (ToS-limited, INFERRED).

---

## 4. Decision table: one-time vs continuous

| Source | Mode | Cadence | Why |
|---|---|---|---|
| Lab repo + student HDD + Oct-2025 scrapes | ONE-TIME import | once | Legacy URLs. Re-check liveness immediately, since many are already dead |
| HF `nyuuzyou/websim` | ONE-TIME | once | Static historical HTML corpus (2024) |
| GitHub repo search (README markers) | ONE-TIME backfill, then CONTINUOUS | backfill once; then daily `created:` slice | New repos arrive constantly (~1–2k/day for Lovable/AI Studio, INFERRED) and repos get deleted |
| GH Archive / BigQuery | ONE-TIME backfill + MONTHLY | monthly | Cheap, complete event stream |
| v0 `sitemap-chats.xml` | **CONTINUOUS** | **daily** | Rolling 20k window. Older chats drop out, so if we miss a window we lose them forever. Includes prompts |
| websim project sitemaps | CONTINUOUS | weekly | ~22k current; lastmod updates daily |
| rocket.new / base44 / meku / readdy template sitemaps | ONE-TIME + QUARTERLY | quarterly | Curated templates, slow churn. A "platform-showcase" stratum |
| Platform galleries (Lovable Launched/community, Bolt gallery published only, Replit, AI Studio gallery, Figma community) | CONTINUOUS | weekly | Galleries churn and apps get unpublished. Biased stratum |
| Common Crawl index | PER RELEASE | ~monthly | New crawl ~every 4–6 weeks. URL feed only |
| Wayback CDX | ONE-TIME backfill + MONTHLY delta (`from=` last date) | monthly | Best historical host list, including dead apps |
| CT (certstream / MerkleMap tail) | CONTINUOUS stream | real-time | Only for per-site-cert platforms and custom domains. Cheap to run on the Mac Mini |
| Social / PH / Reddit / HN | CONTINUOUS | weekly | Small, but adds "launched to the public" apps |
| Re-capture of already-archived apps | CONTINUOUS (longitudinal) | stratified 5–10% panel, monthly | Measures churn, edits and death. "Hidden defaults over time" |
| Control corpora (below) | ONE-TIME | once per study wave | Baseline |

**Archive-on-discovery rule:** because of churn (two of my samples were already dead), every newly discovered URL should be queued for a full rendered capture within 24–72 h.

---

## 5. Sampling strategy (representative, stratified)

- **Sampling frame = union of channels, deduplicated by host.** Tag each record with every channel that found it (`found_via` multi-label), so channel bias can be modeled. Expected frame sizes:
  - GitHub-derived: 500k+ repos, of which roughly 40–60% have deploy URLs (INFERRED from the 100-repo samples)
  - Wayback hosts: 10^4–10^5 per platform (INFERRED)
  - Galleries: ~10^3–10^4
  - Sitemaps: ~6×10^4
- **Strata:**
  - platform (~12)
  - discovery channel (gallery / sitemap / GitHub / crawl / CT / social)
  - creation quarter (2024Q4 to 2026Q4)
  - liveness
  - language (from `<html lang>`)
  - app type (landing / dashboard / game / tool, via an LLM classifier)
- **Allocation:** cap per platform (e.g. ≤50k per platform, plus all of the small platforms) so Lovable and AI Studio do not swamp the rest, and keep sampling weights so platform-level estimates can be reweighted. Within each platform, draw **uniform random** samples from the non-gallery frames (GitHub, Wayback, CC). Gallery and featured apps form their own stratum (popularity-biased), never the main estimate.
- **De-duplication:** remove template clones and remixes (websim remixes, Rocket templates, "Copy App" in AI Studio) using DOM/text SimHash. Keep a `cluster_id`, because "unchanged defaults" is itself a finding.
- **Exclusions / ethics:**
  - Claude/ChatGPT shares: exclude by default (accidental exposure).
  - Bolt back-office rows (unpublished/rejected): exclude, and strip emails.
  - Apps showing personal data (e.g. a birthday page naming a private person, seen on an AI Studio deploy, VERIFIED): keep, but flag `pii_risk`. Do not redistribute screenshots publicly without review.
  - Phishing sites on `created.app`-style domains (see the whois results): run a phishing/malware classifier and quarantine. This is also a Phase-2 "ethical defaults" signal.
  - Respect robots.txt / Content-Signal, use a lab-identifying user agent, and rate-limit per suffix.

## 6. Non-vibe-coded comparison / control corpora

1. **Tranco** top-1M list ([tranco-list.eu](https://tranco-list.eu/)): a random sample stratified by rank bucket (1k, 10k, 100k, 1M). Gives "professional web" norms.
2. **Random hosts from Common Crawl / HTTP Archive** (HTTP Archive crawls CrUX origins, with Lighthouse already computed in BigQuery: [httparchive.org](https://httparchive.org/)). The closest like-for-like baseline for Lighthouse and accessibility metrics.
3. **Human-built small sites on the same hosts:** `*.netlify.app`, `*.vercel.app`, `*.github.io` sites **created before Nov 2022** (pre-ChatGPT), from Wayback or GitHub `created:<2022-11-01`. This controls for hosting and audience (hobby or small business).
4. **Human-made templates:** Vercel templates, HTML5 UP, Start Bootstrap, ThemeForest previews. These are the "design-system default" baseline. vibe-coding defaults (shadcn/Tailwind/Inter/purple gradients) may simply mirror them.
5. **Raw-LLM baseline:** `harisec/vibe-coded-web-apps` (synthetic) and/or our own generations from fixed prompts across platforms (an "audit study": the same 50 prompts into each builder). This is the cleanest way to attribute defaults to the *platform*.
6. **Traditional no-code builders** (Wix `*.wixsite.com`, Squarespace, Webflow `*.webflow.io`, Framer `*.framer.website`): a "non-AI template builder" comparison.

## 7. Practical numbers for the HDD (INFERRED)
- Rendered single-page capture (HTML + CSS/JS + images, no media) for these Vite/React SPAs: ~1–5 MB, plus ~0.5 MB for a full-page PNG/WebP screenshot. At 300k apps × ~4 MB that is about 1.2 TB, which fits in 2.7 TB with room for a monthly re-capture panel and Lighthouse JSON (~0.3–1 MB each).
- GitHub source shallow clones, excluding `node_modules`, are typically <2 MB each, so 500k repos is about 1 TB. Clone selectively: those with a live deploy plus a random sample.
