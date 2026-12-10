# Gallery / showcase discovery: Lovable, Bolt, Base44, Replit, Anything and smaller platforms (galleries_a)

Checked: 2026-12-09, from the Mac Mini (US-NY). Code: `pipeline/vibecap/discovery/{lovable,bolt,base44,replit,anything,other_showcases_a}.py`.
Every adapter runs inside `provenance.run` through `run_adapter`. Each one saves every raw listing and detail response under `sources/<source>/<run_id>/`, so parsing can be audited or redone.

## What "gallery" means here and why it matters for the paper

Platform galleries and showcases are **self-selected, curated and popularity-ordered**. They are a separate stratum (`channel=gallery`) and never the basis of platform-level estimates. Three kinds of listing turned out to be usable:

1. **First-party platform galleries**: Lovable templates, Base44 template gallery, Anything showcase and template marketplace, Floot showcase.
2. **Third-party self-submission directories**: madewithlovable.com, madewithbolt.com. Both run on the same "aardvark" directory software.
3. **Platform-sponsored hackathon galleries on Devpost**: Bolt's World's Largest Hackathon, NIAT x Base44, Lovable-, Replit-, v0- and Figma Make-sponsored events. Devpost galleries are public, server-rendered, allowed by robots.txt, and list "Try it out" links and "Built with" tags.

Rules applied throughout:
- Listing pages are public only, and robots.txt is checked for every URL. That includes pages opened in the headless browser (`ctx.allowed`).
- Requests are paced at ≤1 per second per host over HTTP and ≤1 page every 3 s per host in the browser.
- No logins and no form submission.
- No back-office or REST tables are read with frontend keys.
- Author names and handles are stored only as salted hashes (`author_hash`). Display names that may be real names are never put in `meta`.

## Build-effort (one/few-shot vs complex) signals available per source

| Source | Ground-truth prompt count? | Useful effort or provenance signals in `meta` |
|---|---|---|
| Lovable templates | no | `is_template`, `is_official`, `lovable_project_id`, category, persona. These are **reference builds** (blank/default comparison) |
| madewithlovable / madewithbolt | no | `self_submitted`, custom domain vs `*.lovable.app` (custom domain usually means a launched product), `panel_facts` (business model, audience), `date_added` vs `date_modified` |
| Base44 templates | no | `n_remixes` (clone count), `is_official`, `base44_app_id`, `price_usd`, template kind (app/website) |
| Devpost hackathons | no (self-reports only) | `is_hackathon_entry`, `story_words` (length of write-up), `story_headings`, `how_built_excerpt`, `prompt_count_mentions` (regex hits like "200 prompts" in the write-up: self-reported, unverified), `n_team_members`, `built_with` (stack tags, e.g. supabase/stripe), `is_winner`/`awards`, `n_likes`/`n_comments`, `repo_urls` (→ GitHub commit history: `n_bot_commits` via the GitHub module), `platform_project_urls` (e.g. `bolt.new/~/sb1-…` editor links) |
| Anything showcase/templates | no | `n_likes`, `price_cents`, `rating_*`, `featured_at`, `is_template` |
| Floot showcase | no | `n_likes`, `category`, `story_excerpt` (curated case-study text) |

No gallery in this group exposes the prompt or chat history. The only ground truth in reach comes from the GitHub repos linked from Devpost entries (bot vs human commits). Hackathon entries are by construction **multi-day, iterated builds**. Lovable and Base44 templates and the Anything marketplace are **curated reference apps**. That gives a natural contrast set against the one/few-shot apps expected from CT/sitemap/Wayback frames.

## Sources

### Lovable

| | |
|---|---|
| **`gallery:lovable_templates`** | https://lovable.dev/templates (`/discover` 301 → here) |
| Listing | One server-rendered page (TanStack Start). Every template is embedded as a seroval JS object with `slug, title, category, project_id, url (*.lovable.app), subtitle, subcategory, tags, persona, shownOn, author{username}, date, lastModified` |
| Order | Editorial page order (`rank`). Some `date` values are pinned future sort keys (e.g. `2026-12-31T23:59:59Z`), so `created_at` is unreliable for those |
| Size | **227** templates (146 Websites, 81 Apps) |
| robots | `/templates` allowed. Only `&`/`%26` refinement tails are disallowed |
| Bias | Platform-curated showcase builds by Lovable and partner studios. Use as default references, not as user apps |
| **`gallery:madewithlovable`** | https://madewithlovable.com (independent) |
| Listing | `sitemap_projects.xml`, then one page per project. The page's JSON-LD `WebApplication` gives url, category, abstract, description, datePublished/dateModified, and the author's X URL (hashed) |
| Size | **609** project URLs. About 1 in 20 has no app URL and is recorded as `no_app_url_on_listing` |
| robots | Only `/cp` is disallowed |
| Bias | Self-promotion. Many custom domains (`platform_basis=showcase_claim`: platform attribution rests on the directory's claim until fingerprinted at capture) |
| **`gallery:devpost_lovable`** | 7 Lovable-co-branded Devpost hackathons (2025-06 → 2026-11), small (each ≤190 registrants). Lovable use is not enforced by rules, so `platform_basis` = host or Built-with tag only |
| Dead/skipped | `launched.lovable.dev` → 301 to lovable.dev home (Launched directory removed). `lovable.dev/community` = Discord/events. `/showcase`, `/gallery`, `/explore`, `/apps` 404. `lovable-api.com/projects/community` GET → 405 (back-office API, not used). `/@*` profiles are robots-disallowed |

### Bolt

| | |
|---|---|
| **`gallery:devpost_bolt_wlh`** | https://worldslargesthackathon.devpost.com/project-gallery, "World's Largest Hackathon presented by Bolt", May 30 – Jun 30 2025 |
| Listing | 24 projects/page, **399 pages ≈ 9,573 projects**. Each project page (`devpost.com/software/<slug>`) holds the "Try it out" links, "Built with" tags, likes, submission time (`<time datetime>`), team, and the free-form write-up |
| Deploy URL rule | The first link that is not a repo, store, video, social or platform editor link. Platform-hosted deploys (`*.bolt.host`, `*.lovable.app`, …) come first. `*.netlify.app` is common, because Bolt deployed to Netlify in 2025. Repo links go to `repo_url`. Projects with no web link are `no_web_app_link` (≈10% in the test) |
| Platform | Rules required building primarily with Bolt.new, so `platform=bolt` with `platform_basis` ∈ {host, built_with_tag, hackathon_rule} |
| robots | devpost.com and subdomains allow all (only named bad bots are blocked) |
| Bias | Hackathon entries: effortful, time-boxed, prize-motivated, often team-built. Many are dead after the event. Default order is winners first, then popularity |
| Time | 1 gallery request per 24 projects plus 1 request per project → ~2.7 h for the full gallery at 1 req/s |
| **`gallery:madewithbolt`** | https://madewithbolt.com, same software as madewithlovable. **29** projects, sitemap last updated 2025-07 (stale). Mostly custom domains |
| Dead/skipped | `bolt.new/gallery`, `/showcase`, `/community`: 404. **`bolt.new/~/explore` exists but robots.txt disallows `/~`, so skipped.** `/templates` → login. `bolt.new/cms/sitemap.xml` is marketing, glossary and template articles. builtwithbolt.com and boltshowcase.com are parked. The old gallery's Supabase `gallery_projects` table (frontend anon key, includes emails and rejected rows) is **not used**: it is a back-office table |

### Base44

| | |
|---|---|
| **`gallery:base44_templates`** | https://base44.com/templates via `base44.com/sitemap.xml` |
| Listing | **1,243** `/templates/{apps,websites}/view/<slug>` pages in the sitemap (sitemap order, alphabetical by slug). Each page is server-rendered with JSON-LD `SoftwareApplication` (name, description, creator, UseAction count = clones) and an embedded route record (`liveUrl` = `*.base44.app`, `isOfficial`, `apiType`, `frameable`, remix link with the 24-hex Base44 app id) |
| Nature | Mostly **ordinary user apps that makers published as remixable templates** (`is_official=false` in all 20 tested). Recorded as `is_template=True` plus `is_official` |
| robots | Allow all |
| Bias | Makers who chose to share, and template-friendly genres (trackers, CRMs, dashboards). The 1-request-per-page crawl takes ≈21 min |
| **`gallery:devpost_base44`** | NIAT x Base44 (Nov 2025, Indian student hackathon), ≈28 pages ≈ 670 projects. Rules centred on Base44 (`platform_required=True`) |
| Skipped | `/showcase`, `/explore` 404. `/apps` → homepage. Localised sitemaps duplicate the same templates |

### Replit

| | |
|---|---|
| First-party gallery | **None exists any more.** `replit.com/gallery` → homepage. `/showcase` and `/templates` 404. `replit.com/community` (community-hub.replit.app) is member profiles, events and programs. The profile sitemaps list people, so they are not used. Other sitemaps are marketing pages |
| **`gallery:devpost_replit`** | Replit-co-branded Devpost hackathons: Origin Weekend Fall 2026 (x Replit), MTC x Replit x Manara West Buildathon, REPLIT UG Hackathon. Small (≈200 projects in total). Replit use is not enforced, so attribution is by `*.replit.app` host or Built-with tag only |

### Anything (ex create.xyz)

| | |
|---|---|
| **`gallery:anything_showcase`** | https://www.anything.com/showcase plus https://www.anything.com/templates |
| Listing | Client-rendered (Next.js + Apollo). The page's own GraphQL calls: `publicProjectGroups(sortOption: CURATED, first: 12)` for the showcase and `templateListings(first: 12)` for the marketplace, paged by infinite scroll. We **render the page and record the responses it requests**. The endpoint is never called directly. Each `/share/<id>` or `/templates/<slug>` page is then opened to read the `*.created.app` URL |
| Access note | Plain HTTP (curl/httpx) to www.anything.com returns a **Vercel Security Checkpoint (429)**. A normal headless Chromium with our identifying UA loads the pages without any evasion. Pace is 1 page per 3 s. *Flag for IRB/ToS review: this is a bot-mitigated site, even though robots.txt allows all.* |
| Size | Showcase: 17 (totalCount, curated). Marketplace: only 24 reachable through the UI (see below) |
| Fields | id, name, slug, likesCount, public `username` (hashed). Display names, often real names, are dropped. Templates: title, description, tags, price, rating, featuredAt |
| Bias | Curated/featured. Marketplace = paid templates by sellers |

### Smaller platforms (other_showcases_a)

| Platform | Result |
|---|---|
| **Floot**: `gallery:floot_showcase` | https://floot.com/en/showcase, server-rendered, **~70** curated projects. The detail page `/en/showcase/<id>` has the "Visit Website" link (custom domains or `*.floot.app`), creator display name (hashed), category, likes and a case-study text. robots allow all (explicitly also AI crawlers) |
| Mocha | `getmocha.com` (mocha.app 301 → there) did not resolve (DNS) from our network on 2026-12-09. Skipped |
| Emergent | `app.emergent.sh/showcase` redirects to `/landing?returnUrl=/showcase` (**login wall**). `emergent.sh/showcase` 404. Skipped |
| Same.new | Vercel checkpoint (429) for HTTP. The rendered homepage has no showcase or gallery link. Skipped |
| Hostinger Horizons | horizons.hostinger.com → ai-builder.hostinger.com (app shell). `hostinger.com/ai-builder/showcase` 404. No showcase found |
| Dyad | Desktop/local tool. Sitemap is docs and blog only. No gallery |
| **v0**: `gallery:devpost_v0` | Found while probing: "H0: Hack the Zero Stack with Vercel v0 and AWS Databases" (May–Jun 2026, ~9.5k registrants) and "Foru.ms x v0". Overlaps in platform with the v0-chats sitemap adapter (dedupe by app_id) |
| **Figma Make**: `gallery:devpost_figma_make` | "Figma Make-a-thon @ Waterloo" (Nov 2025). Small |

Devpost hackathons were found with the public hackathon search behind https://devpost.com/hackathons (`/api/hackathons?search=<platform>`), keeping events whose **title** names the platform. Events with only a sponsor prize for a platform are **not** included.

## Test runs (limit = 20, scratch archive, 2026-12-09)

| Source (`SOURCE`) | Module | Yielded | With live URL | Excluded (reason) | Platform set | Est. full listing | Full-run time at politeness limits |
|---|---|---|---|---|---|---|---|
| `gallery:lovable_templates` | lovable | 227 (full run) | 227 | 0 | lovable 227 | **227** | 1 request |
| `gallery:madewithlovable` | lovable | 20 | 19 | 1 `no_app_url_on_listing` | lovable 19 | **609** | ~10–20 min |
| `gallery:devpost_lovable` | lovable | 20 | 16 | 4 `no_web_app_link` | lovable 16 | ~300–500 (7 events) | ~15 min |
| `gallery:devpost_bolt_wlh` | bolt | 20 | 18 | 2 `no_web_app_link` | bolt 18 (11 by Built-with tag, 7 by hackathon rule) | **~9,573** | ~2.7 h (1 detail request per project) |
| `gallery:madewithbolt` | bolt | 20 | 18 | 2 `no_app_url_on_listing` | bolt 18 | **29** | <1 min |
| `gallery:base44_templates` | base44 | 20 | 20 | 0 | base44 20 (all `is_official=false`) | **1,243** | ~21 min |
| `gallery:devpost_base44` | base44 | 20 | 18 | 2 `no_web_app_link` | base44 18 | ~670 | ~12 min |
| `gallery:devpost_replit` | replit | 20 | 17 | 3 `no_web_app_link` | replit 6, lovable 1 (host), none 10 | ~200 | ~4 min |
| `gallery:anything_showcase` | anything | 20 (17 showcase + 3 templates) | 16 | 4 `no_app_url_on_listing` (share page shows no created.app link, likely unpublished) | anything 16 | 17 showcase + **24 templates reachable** | ~3 min (browser, 3 s/page) |
| `gallery:floot_showcase` | other_showcases_a | 20 | 18 | 2 `no_app_url_on_listing` (internal/mobile tools) | floot 18 | **~70** | ~2 min |
| `gallery:devpost_v0` | other_showcases_a | 20 | 19 | 1 | v0 19 | H0 is large (~9.5k registrants; submissions not yet counted) | hours |
| `gallery:devpost_figma_make` | other_showcases_a | 20 | 7 | 13 `no_web_app_link` (these entries list no links) | figma_make 7 | ~25 | <1 min |

Anything marketplace: the GraphQL connection reports `hasNextPage=true` after 24 items, but the page never requests more (no load-more control, and scrolling triggers nothing). So only **24 marketplace templates are reachable** without calling the API directly, which we do not do.

A realistic pilot yield from this group, after dead-link and no-URL exclusions, is about 11–12k candidate URLs. WLH dominates at ~8.6k.

## Known issues / open questions

- **Platform attribution of custom domains** (madewith*, Devpost, Floot) depends on the listing's claim or the hackathon rules. Capture-time fingerprints (`fingerprints.json`) should confirm it. Treat `platform_basis in (showcase_claim, hackathon_rule)` as provisional.
- **Devpost "Try it out" links** sometimes point to a marketing site and not the app (e.g. `tailorlabsai.com/dashboard?demo=…`). Other links are kept in `meta.other_app_urls`.
- **Hackathon apps are effortful by design.** This is a feature for the complex stratum, not a representative sample.
- **Anything's Vercel checkpoint**: decide whether browser-based listing of a bot-mitigated site is acceptable under the IRB/ToS review (the volume is tiny).
- Running two `run_adapter` processes at once raised `sqlite3.OperationalError: database is locked`. Discovery runs should be serialised, or `state.connect` needs a busy timeout. That is an integrator issue, not an adapter one.
