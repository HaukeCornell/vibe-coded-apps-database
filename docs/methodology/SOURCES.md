# Discovery sources

One row per discovery adapter (`SOURCE` string), filled on 2026-12-09 by the integrator from the
adapter authors' notes (`pipeline/notes/galleries_a.md`, `galleries_b.md`, `github_legacy.md`) and
the adapters' `DESCRIPTION` strings. Run-level counts are not typed here; they come from
[generated/methods_numbers.md](generated/methods_numbers.md) §1. `vibecap sources` lists the
adapters that currently load (24 sources in 16 modules on 2026-12-09).

**Column guide.** *Listing mechanism* says how the list is read: HTML page, public JSON that the
listing page itself calls, sitemap, or search API. *Ordering* is the order the listing presents,
which matters for popularity bias. *Effort signals* are the `EFFORT_META_KEYS` (and extra keys) the
source exposes. *robots* is the robots.txt status for the listing paths on the date checked.
*Status* is one of used, partial, skipped (with reason) or dead. *Size* is the full listing size
estimated on 2026-12-09.

All HTTP discovery uses `config.DISCOVERY_UA` (research token + contact URL), checks robots.txt
for every URL (also for pages opened in a headless browser), and waits ≥1 s between requests to one
host (≥3 s per page in a browser). Raw listing responses are stored in `sources/<source>/<run_id>/`.
Author handles are stored only as salted hashes (D-020).

## Summary table

| SOURCE | Module | Channel | Platform(s) | Listing URL | Listing mechanism | Ordering | Fields captured | Effort signals | robots | Rate | Known biases | Size | Date checked | Status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| gallery:lovable_templates | lovable | gallery | lovable | lovable.dev/templates | one server-rendered page; seroval JS object per template | editorial page order; some `date` values are pinned future sort keys | slug, title, category, project id, `*.lovable.app` URL, tags, persona, date | `is_template`, `is_official` (reference builds) | allowed (only `&` refinement tails disallowed) | 1 request | platform-curated showcase builds; not user apps | 227 | 2026-12-09 | used |
| gallery:madewithlovable | lovable | gallery | lovable (showcase claim) | madewithlovable.com | `sitemap_projects.xml` → project page JSON-LD | sitemap order | url, category, abstract, description, published/modified dates, author (hashed) | `self_submitted`, custom domain, panel facts | allowed (only `/cp` disallowed) | ≤1 req/s | self-promotion; many custom domains, platform attribution provisional | 609 | 2026-12-09 | used |
| gallery:devpost_lovable | lovable | gallery | lovable (host or Built-with tag) | 7 Lovable-co-branded Devpost hackathons | Devpost gallery pages + project pages | winners first, then popularity | Try-it-out links, Built-with tags, likes, submitted time, team size, write-up | `story_words`, `how_built_excerpt`, `prompt_count_mentions` (self-report), `repo_urls`, `n_likes` | allowed | ≤1 req/s | hackathon entries: effortful, time-boxed, often dead after the event | ~300–500 | 2026-12-09 | used |
| gallery:devpost_bolt_wlh | bolt | gallery | bolt (host, tag or hackathon rule) | worldslargesthackathon.devpost.com/project-gallery | Devpost gallery (24/page, 399 pages) + project pages | winners first, then popularity | as devpost_lovable; `platform_project_urls` (bolt.new editor links) | as devpost_lovable | allowed | ≤1 req/s (~2.7 h full) | hackathon entries; many deploy to `*.netlify.app` | ~9,573 | 2026-12-09 | used |
| gallery:madewithbolt | bolt | gallery | bolt (showcase claim) | madewithbolt.com | sitemap → project page JSON-LD (same software as madewithlovable) | sitemap order | as madewithlovable | as madewithlovable | allowed | ≤1 req/s | stale (sitemap last updated 2025-07) | 29 | 2026-12-09 | used |
| gallery:base44_templates | base44 | gallery | base44 | base44.com/templates (via base44.com/sitemap.xml) | sitemap → server-rendered page with JSON-LD + route record | sitemap order (alphabetical by slug) | name, description, `liveUrl` (`*.base44.app`), `is_official`, Base44 app id, price | `n_remixes` (clone count), `is_template`, `is_official` | allow all | ≤1 req/s (~21 min) | makers who chose to share; template-friendly genres | 1,243 | 2026-12-09 | used |
| gallery:devpost_base44 | base44 | gallery | base44 (hackathon rule) | NIAT x Base44 Devpost hackathon | Devpost gallery + project pages | winners first, then popularity | as devpost_lovable | as devpost_lovable | allowed | ≤1 req/s | Indian student hackathon | ~670 | 2026-12-09 | used |
| gallery:devpost_replit | replit | gallery | replit (host or tag only) | 3 Replit-co-branded Devpost hackathons | Devpost gallery + project pages | winners first, then popularity | as devpost_lovable | as devpost_lovable | allowed | ≤1 req/s | small; Replit use not enforced (6/20 attributed in test) | ~200 | 2026-12-09 | used |
| gallery:anything_showcase | anything | gallery | anything | anything.com/showcase, /templates | headless Chromium renders the page; the GraphQL responses the page itself requests are recorded (endpoint never called directly); share pages give `*.created.app` URL | curated (`CURATED`); marketplace order | id, name, slug, likes, username (hashed), template price/rating | `n_likes`, `is_template` | allow all, but plain HTTP gets a Vercel bot checkpoint (429) | 1 page / 3 s | curated/featured; paid marketplace; **needs IRB/ToS decision (bot-mitigated site)** | 17 showcase + 24 templates reachable | 2026-12-09 | partial (pending decision) |
| gallery:floot_showcase | other_showcases_a | gallery | floot (showcase claim) | floot.com/en/showcase | server-rendered list + detail pages | page order | Visit-Website link, category, likes, case-study excerpt, creator (hashed) | `n_likes`, `story_excerpt` | allow all (also AI crawlers) | ≤1 req/s | curated case studies | ~70 | 2026-12-09 | used |
| gallery:devpost_v0 | other_showcases_a | gallery | v0 (hackathon rule) | H0 (Vercel v0 + AWS) and Foru.ms x v0 Devpost hackathons | Devpost gallery + project pages | winners first, then popularity | as devpost_lovable | as devpost_lovable | allowed | ≤1 req/s | hackathon; large event | large (~9.5k registrants) | 2026-12-09 | used |
| gallery:devpost_figma_make | other_showcases_a | gallery | figma_make (hackathon rule) | Figma Make-a-thon @ Waterloo | Devpost gallery + project pages | winners first | as devpost_lovable | as devpost_lovable | allowed | ≤1 req/s | many entries list no links (13/20) | ~25 | 2026-12-09 | used |
| sitemap:v0_chats | v0 | sitemap | v0 | v0.app/sitemap-chats.xml | sitemap (rolling window) → chat page RSC payload | lastmod, newest first; rolling 20k window | title, model(s), fork/template origin, created/last message time | **`n_user_prompts`, `prompt_text_first`** (ground truth), `n_versions`, `n_auto_messages`, `active_days`, `is_remix_of` | allow all | ≤1 req/s (~10–20 h full, ~22 GB transfer) | public chats only; recency window; **no deploy URL exposed** (recorded `no_deploy_url`; calibration only) | 20,000 | 2026-12-09 | used (calibration) |
| gallery:v0_templates | v0 | gallery | v0 | v0.app/templates/{top,newest,<category>} + sitemap-templates.xml | server-rendered first screen of each listing; stale sitemap | popularity / newest | title, description, category, tags, `vercelDeploymentUrl`, generating chat id | `n_remixes` (uses), `n_likes` | allow all | ≤1 req/s | curated, includes Vercel/partner templates; sitemap mostly dead entries | 337 live ids | 2026-12-09 | partial |
| sitemap:websim_projects | websim | sitemap | websim | websim.com/sitemap-projects.xml | sitemap → project page loader data (turbo-stream), JSON-LD fallback | views, descending | project, revision, model, remix parent, views/likes | `n_revisions`, `is_remix_of`, `n_views`, `n_likes`; `n_user_prompts=1` when `n_revisions==1` | allowed (`/api/v1/*` disallowed, not used) | ≤1 req/s (~6–7 h full) | popularity-ordered; games/toys; high remix share; Discord ids dropped | 21,993 | 2026-12-09 | used |
| template:rocket_templates | rocket | template | rocket | rocket.new/sitemap-templates.xml | sitemap → template page RSC | sitemap order | `previewURL`, thread id, category, sections | none (`platform_made=True`) | allowed (`/app/`, `/api/` disallowed) | ≤1 req/s (~6 h, ~17 GB) | made by Rocket itself (programmatic variants) | 19,696 | 2026-12-09 | used (reference only) |
| gallery:rocket_showcases | rocket | gallery | rocket | rocket.new/sitemap-showcases.xml | sitemap → landing page with embedded deploy | sitemap order | `*.public.builtwithrocket.new` URL | none | allowed | ≤1 req/s | platform-curated | 29 | 2026-12-09 | used |
| gallery:meku_community | meku | gallery | meku | meku.dev/community | public unauthenticated listing JSON the page itself calls (`backend.meku.dev/api/communities-list`) | newest first; featured flag | id, name, subdomain (`*.meku.app`), template id, category | `n_remixes`, `featured` | meku.dev allow all; backend has no robots.txt | ≤1 req/s (~410 requests) | community opt-in | 20,194 | 2026-12-09 | used |
| gallery:figma_make_community | figma_make | gallery | figma_make | figma.com/community/make + 9 categories | headless Chromium with `config.USER_AGENT` (WAF 403s the discovery UA) | first screen of each category | community file id/slug; 34 featured `*.figma.site` mappings | none | `/community` allowed, `/make/*` disallowed | 1 page / 3 s | only featured examples have a deploy URL; **needs lead/IRB decision on UA** (`FIGMA_ENABLED`) | 274 files, 34 sites | 2026-12-09 | partial (pending decision) |
| gallery:readdy_templates | readdy | gallery | readdy | readdy.ai/website-templates | one page embeds all templates | page order | `preview.amazingsite.co/preview/<project>/<version>` | none (`platform_made`) | allowed (`/api`, `/home*` disallowed) | 1 request | made by Readdy | 410 | 2026-12-09 | used (reference only) |
| template:readdy_ai_builder | readdy | template | readdy | readdy.ai/sitemap-template-ai.xml | sitemap → page with one embedded example | sitemap order | `readdy.link/preview/<project>/<version>` | none (`platform_made`) | allowed | ≤1 req/s | made by Readdy | 170 unique | 2026-12-09 | used (reference only) |
| gallery:macaly_community | other_showcases_b | gallery | macaly | macaly.com/sitemap.xml → /community/project/<slug> | sitemap → project page RSC | sitemap order | `liveUrl`, likes, views, forks, category | `n_remixes`, `n_likes`, `n_views` | `/community/r/` (redirector) disallowed → those projects excluded | ≤1 req/s | 13/20 only reachable via disallowed redirector | 630 | 2026-12-09 | partial |
| github:readme_markers | github_readme | github | lovable, v0, ai_studio, base44, figma_make, rocket, dyad (+ bolt opt-in) | api.github.com/search/repositories (+ code search for bolt) | search API, sliced by `created:` windows (≤1000 hits each), platforms round-robin | newest window first; best match within | repo, stars, forks, language, topics, homepage → deploy URL, README platform links | **`n_bot_commits`, `n_human_commits`, `repo_active_days`**, `n_lovable_edit_ids`, `n_bot_commits_substantive`, `n_platform_merges` | n/a (API; no robots.txt) | authenticated 5000/h core, ≥2.1 s between searches | users who connect GitHub, keep default README and set a homepage (~30% have a deploy URL); exported code over-represented | 100k+ marker repos | 2026-12-09 | used |
| legacy:repo_2025 | legacy | legacy | lovable, meku, bolt, base44, replit | `docs/phase1_research/recoup_urls.csv` (2025 – early-2026 lab scrapes) | file import; Bolt moderation status from the old gallery dumps (status/published only; author fields never read, D-008) | n/a | URL only | none | n/a | none | ad-hoc collection; heavy on Bolt hackathon submissions; survivorship | 7,871 rows → 2,231 sightings (1,406 eligible) | 2026-12-09 | used |
| control:github_prechatgpt | controls | control | none (human-built, pre-ChatGPT) | api.github.com/search/repositories | one query per stratum (host suffix × language × year 2017–2022); homepage must be on vercel.app / netlify.app / github.io | best match, round-robin across strata | repo metadata, homepage, `react_signal`, `vite_signal` | none | n/a (API) | as github | popular repos (median 99 stars), tutorial clones, mirrors; needs human screening | 36 strata | 2026-12-09 | used |
| legacy:student_hdd | legacy (not registered) | legacy | several | student hard drive | stub (NotImplementedError) | n/a | — | — | n/a | — | — | — | 2026-12-09 | not implemented |

## Skipped or failed sources

| Source / URL | Platform | Reason skipped | Date checked | Note file |
|---|---|---|---|---|
| Bolt gallery Supabase table | bolt | back-office table read with a front-end key; contains e-mail addresses and unpublished submissions (D-008, D-009) | 2026-12-09 | PHASE1_PLAN §0 |
| Certificate Transparency for platform subdomains | all | wildcard certificates (D-010) | 2026-12-09 | docs/phase1_research/r_platforms.md |
| launched.lovable.dev | lovable | dead: 301 to lovable.dev home (Launched directory removed) | 2026-12-09 | notes/galleries_a.md |
| lovable.dev/{showcase,gallery,explore,apps}; `lovable-api.com/projects/community` | lovable | 404; back-office API (405), not used | 2026-12-09 | notes/galleries_a.md |
| bolt.new/gallery, /showcase, /community | bolt | 404 | 2026-12-09 | notes/galleries_a.md |
| bolt.new/~/explore | bolt | robots.txt disallows `/~` | 2026-12-09 | notes/galleries_a.md |
| replit.com/gallery, community hub | replit | no app gallery (redirect to home; hub lists people, not apps) | 2026-12-09 | notes/galleries_a.md |
| base44.com/showcase, /explore | base44 | 404 | 2026-12-09 | notes/galleries_a.md |
| Anything marketplace beyond 24 items | anything | the UI never loads more; we do not call the GraphQL API directly | 2026-12-09 | notes/galleries_a.md |
| app.emergent.sh/showcase | emergent | login wall | 2026-12-09 | notes/galleries_a.md |
| getmocha.com | mocha | DNS failure / no gallery | 2026-12-09 | notes/galleries_a.md, galleries_b.md |
| same.new | same | bot checkpoint; no showcase | 2026-12-09 | notes/galleries_a.md |
| Hostinger Horizons, Dyad, Tempo, Magic Patterns | various | no showcase or gallery | 2026-12-09 | notes/galleries_a.md, galleries_b.md |
| rocket.new/{community,showcase,remix} | rocket | marketing homepage; no user gallery | 2026-12-09 | notes/galleries_b.md |
| v0 listing pages beyond the first screen | v0 | client API; not called | 2026-12-09 | notes/galleries_b.md |
| v0 chat deploy URLs | v0 | not exposed on public chat pages | 2026-12-09 | notes/galleries_b.md |
| macaly.com/community/r/<id> | macaly | robots.txt disallows the redirector | 2026-12-09 | notes/galleries_b.md |
| Bolt `sb1-*` repo names | bolt | homepage always `stackblitz.com/edit` (editor, not a deployment) | 2026-12-09 | notes/github_legacy.md |

## Per-source detail

The full per-source notes (pagination, raw snapshot layout, field mapping, `excluded_reason`
values, test runs) are kept with the code and are part of this document by reference:

- `pipeline/notes/galleries_a.md`: Lovable, Bolt, Base44, Replit, Anything, Floot and the Devpost
  hackathon galleries (Lovable, Bolt WLH, Base44, Replit, v0, Figma Make).
- `pipeline/notes/galleries_b.md`: v0 chats and templates, websim, Rocket, Meku, Figma Make
  community, Readdy, Macaly.
- `pipeline/notes/github_legacy.md`: GitHub README markers, the GitHub effort enrichment
  (platform bot identities and how bot commits map to prompts), the legacy 2025 seeds, and the
  pre-ChatGPT control group.

### Exclusion reasons used by discovery (`discoveries.excluded_reason`)

| Reason | Meaning | Sources |
|---|---|---|
| `no_web_app_link` | Devpost entry lists no web app link | devpost_* |
| `no_app_url_on_listing` | listing page shows no app URL (often unpublished) | madewith*, anything, floot |
| `no_deploy_url` | no deployed URL (v0 chats, Figma community files, repos without homepage) | v0, figma_make, github |
| `listing_dead` | listing entry deleted ("This generation was deleted…") | v0_templates |
| `deploy_url_behind_disallowed_redirect` | only reachable via a robots-disallowed redirector | macaly |
| `bolt_not_approved_in_gallery` | legacy Bolt URL never approved + published in the gallery | legacy |

### Platform attribution caveats

- `meta.platform_basis` ∈ {`host`, `built_with_tag`, `hackathon_rule`, `showcase_claim`}. The last
  two are provisional until confirmed by capture-time fingerprints (`derived/fingerprints.json`).
- Platform-made content (`platform_made=True`: Rocket templates, Readdy) and official templates
  (`is_template`, `is_official`) are analysed separately from user apps (D-017, D-024).
