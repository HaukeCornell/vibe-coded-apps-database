# Discovery sources, batch C (AI app-builder platforms' own listings)

Checked and tested live on **2026-12-10** from the Mac Mini (US-NY). Code:
`vibecap/discovery/platforms_c.py` (one module, `ADAPTERS` list). Shared helpers come from `v0.py`
(`fetch_capped`, `parse_sitemap`, `next_flight`, `select_items`, `snapshot_diff`).

All requests used `config.DISCOVERY_UA`. robots.txt was checked before every request (including
redirect hops), and requests to one host were spaced at least 1 s apart. The listing step needed no
browser, login, API key or WAF workaround. The only exception is a few one-off manual checks: ToS
pages and liveness checks were loaded in headless Chromium with `config.USER_AGENT`. Every run saves
its listing (robots.txt, directory page or sitemaps) gzipped under `sources/<source>/<run_id>/`, and
records `*_added_since_prev` / `*_removed_since_prev` counts against the previous run's snapshot.
Per-app pages are not stored raw, only the fields we extract. Sampling follows batch B: without a
limit, entries are taken in listing order; with a limit, a seeded random sample (seed 20261209) is
drawn and the listing position is kept in `rank`.

`ids.py` changes (additive only):
- **Host suffixes added:** `manus.space`→manus, `blinkusercontent.com` / `sites.blink.new` /
  `blinkpowered.com`→blink, `rosebud.ai`→rosebud, `spawn.co`→spawn.
- **Path-keyed hosts added:** `rosebud.ai`, `spawn.co` and `blink.new`. Each game, or listing page,
  is one app.

`registry.MODULES` gains `platforms_c`.

## Effort ground truth

| Source | Signal | Quality |
|---|---|---|
| Spawn | `n_versions` = total number of *publishes* (released versions) of the game; `posted_at`, `last_published_at`, `created_at` | A good proxy, but publishes undercount edits. Range in the test: 1–153. |
| Rosebud | plays, likes, comments, `is_remixable`; `is_remix_of` / template role when the game's record is seen as a "related game" on another page | Popularity, plus provenance in a few cases (0/20 in the test). |
| Manus (both) | none | Could later be enriched from each site's own `/sitemap.xml` (page count). Not done. |
| Blink (disabled) | `computed.versions_count` (1, 2, 3 … 250, apparently capped at 250), `build_time_minutes` (only 1 or 120 seen, so it looks heuristic) | Unusable while there is no live URL (see below). |

## Sources

### `sitemap:manus_space` (channel sitemap)
- **URL:** https://manus.space/robots.txt. Besides `User-Agent: * / Allow: / / Disallow: /api/*` it
  has one `Sitemap: https://<name>-<8 chars>.manus.space/sitemap.xml` line per published Manus site:
  **4,314** on 2026-12-10. One request per run; no per-site requests during discovery.
- **Platform:** Manus (manus.im), a general AI agent whose "web development" mode builds and hosts
  sites and apps on `*.manus.space`. Pages carry `manus-analytics.com` and `files.manuscdn.com`
  scripts.
- **Fields:** host only (subdomain = site name + random suffix). No dates, author or effort data.
- **Live test:** 20/20 returned HTTP 200 with Manus fingerprints.
- **Biases:** we don't know if the list holds every site or a rolling or recent window; the per-run
  diff will show. Content is very mixed: apps, landing pages, menus, school event pages, and some
  personal pages (e.g. a "For Rasha · from Mahmoud" greeting page). Arabic and Chinese content is
  heavily represented.
- **Full run:** 1 request; yields all ~4.3k sites.

### `sitemap:manus_directory` (channel sitemap)
- **URL:** https://manus.space/directory, a plain, crawler-facing `<ul>` of **622** custom domains
  served by Manus hosting (robots allows `/directory` explicitly). One request.
- **Fields:** URL only. All entries are custom domains, so the owner pays and has a real business or
  personal site. Platform attribution rests on the listing; captures also show
  `manus-storage` / `manus-analytics`.
- **Live test:** 18/20 returned 200. The other 2 (rimecache.com, yi-cheng.net) redirect to a third
  domain that is live, but curl failed on the redirect chain.
- **Biases:** small-business sites dominate (roofing, salons, catering).

### `gallery:rosebud_games`
- **URL:** https://rosebud.ai/sitemap.xml has **830** `/play/<slug>` game pages, plus category pages
  `/play/c/*`, which we drop. robots.txt allows `/play`; it disallows `/edit/` and `/profile/`.
- **Page:** server-rendered Next.js, about 200 KB. JSON-LD `VideoGame` gives the name, description,
  genre, play and like counters and the author handle. The RSC gives `projectId`,
  `projectCreatedAt`, `revisionId`, `creatorUsername`, `isRemixable` and the comment count. Records
  of related games carry `source_project` (template, `template_role` e.g. `one_shot`) and
  `clones_count`. We use them when that related game is itself visited later.
- **App URL:** the `/play/<slug>` page itself. The game runs inside it (path-keyed, like websim).
- **Live test:** 20/20 pages returned 200 and parsed. Plays ranged from 128 to 10.8k.
- **Biases:** games only. The sitemap appears to hold the popular or curated subset; the
  in-product feed is larger but served by a client API, which we do not call.
- **Full run:** 831 requests, about 170 MB, about 15 min.

### `gallery:spawn_games`
- **URL:** https://www.spawn.co/sitemap.xml has 10.8k URLs, of which **7,764** are `/@<user>/<game>`
  pages (the rest are profiles and `/mods/*`). robots.txt allows everything except `/admin`, `/api`
  and `/internal` (`Content-Signal: ai-train=yes`).
- **Platform:** Spawn ("describe anything and Savi, your AI game builder, makes it with you"), a
  multiplayer AI game maker.
- **Page:** about 430–580 KB, Next.js RSC with a React-Query cache. Two layouts exist: (a) a `game`
  record with the nested app (`games.adventure_name`) and the creator profile; (b) separate app and
  stats records. The parser handles both (the first test hit 4/20 failures on layout b, fixed; the
  re-test was 20/20). The publishes query gives `total` = number of published versions.
- **App URL:** the game page (path-keyed). The game runs in an iframe (`play.spawn.co` /
  `spawnfile.io`).
- **Biases:** games only; very recent platform (posts from 2026); many games have fewer than 10
  plays.
- **Full run:** about 7.8k requests, about 4 GB transferred, about 2.5–3 h.

### `gallery:blink_projects` (**disabled**, `BLINK_ENABLED = False`)
- **URL:** https://blink.new/sitemap.xml → `/sitemap-projects/0..46`, **467,425** `/p/<slug>`
  pages, newest first (lastmod 2025-04 → today). robots.txt allows `/p/`; it disallows `/project/`
  and `/api/`.
- **Page:** about 450 KB. The RSC `data` object has `project` (id, name, description,
  `deployment_url`), `creator` (username **and display name**; we keep the username only, hashed),
  `stats` (likes, remixes and views, almost always 0), `ai` (an AI-assigned category, tags and
  quality score; the page copy itself is AI-written SEO text) and `computed` (`versions_count`,
  `build_time_minutes`).
- **Why disabled:**
  - `deployment_url` is `https://<id>.blinkusercontent.com/?__bpt=<signed token, 7-day expiry>`.
    Per https://blink.new/docs/launch/publish, `blinkusercontent.com` is the owner's **private
    preview** ("Who sees it: You, while building"). Without the token it shows "AUTHORIZED USERS
    ONLY". Using the token would mean reading a private preview that Blink leaks into a public page,
    which is outside "public content only". The adapter never uses or stores the token.
  - The public production URL is `<chosen-name>.blinkpowered.com` or a custom domain. The name is
    user-chosen and not on the page.
  - `<id>.blinkpowered.com` was live for **0 of 101** projects tested: 60 random, 20 random and 41
    "featured" on /explore.
- **What the code does if enabled:** it checks `<id>.blinkpowered.com` (one small request). When the
  slug already equals the project id, it skips the 450 KB page for unpublished apps, and it records
  them as `not_published`.

## ToS status (bot clauses)

| Platform | Clause | Notes |
|---|---|---|
| Manus (manus.im/terms) | (v) no "spiders, robots, scrapers, crawlers … to 'scrape' or download data from any web pages contained in the Services" | Our listing reads manus.space/robots.txt and /directory, pages evidently published *for* crawlers. Captures of user sites hit user content, not the Manus service UI. |
| Rosebud (rosebud.ai/terms-of-service) | (xi) no "spiders, crawlers, robots, scrapers, automated tools … to access the Services; or … archive any substantial portion" | 830 pages at 1 req/s; the sitemap is offered to crawlers. |
| Spawn (spawn.co/terms-of-service) | (n) no "automated system, including robots, spiders, offline readers, to access the Services, other than through [Spawn's] APIs and tools" | robots.txt explicitly allows everything relevant and signals `ai-train=yes`. |
| Blink (blink.new/terms) | no crawler clause; it prohibits "unauthorized access" and circumventing limits | This is a further reason not to use preview tokens. |

These clauses are the same kind as those already accepted for earlier sources. They need the
standard PI/IRB sign-off: polite, robots-compliant, research use, public pages only.

## Checked and skipped (2026-12-10)

| Candidate | Reason |
|---|---|
| Google AI Studio apps (aistudio.google.com/apps, ai.studio/apps) | `/apps` and `/app` are robots-disallowed and redirect to Google sign-in. No public gallery. (Legacy seeds already cover ai.studio links.) |
| Claude artifacts (claude.site, claude.ai/artifacts, /public/artifacts) | claude.site robots `Disallow: /`. claude.ai artifact pages return 403 (Cloudflare) to our UA and need login. The sitemap lists no artifacts; there is no public index. |
| Gemini Canvas shares | Share pages are reachable only by individual link. gemini.google.com/sitemap.xml has no shares; `/app/` is disallowed. |
| Manus use-case gallery (manus.im/usecase-from-user, /usecase-official-collection) | Client-rendered; entries are agent task replays (`/share/`), not deployed sites. |
| Genspark (genspark.ai) | Re-checked in a browser (see Inclusion check): there is no public gallery of user-made outputs. Not built. |
| YouWare (youware.com) | Re-checked in a browser (see Inclusion check): it fails IC3 under our rules, and only 24 items can be listed while honouring robots.txt. Not built. |
| Firebase Studio | No gallery; firebase.studio sitemap → firebase.google.com blog. |
| Bubble AI | bubble.io showcase is not AI-specific; `/site/*` is disallowed. |
| Dyad (dyad.sh) | Local desktop app; sitemap has docs and blog only. |
| vly.ai | SPA; sitemap.xml returns HTML; no gallery links. |
| Leap.new | `/ideas` (112) are client-rendered prompt-idea pages, not user apps; `/preview/` and `/remix/` are disallowed. |
| Orchids (orchids.app) | 503 on robots.txt and the homepage at check time. Recheck later. |
| Chef by Convex | chef.convex.dev redirects to convex.dev/ai marketing; no showcase. |
| Pythagora | Now pazi.ai; `/share/` is disallowed; no gallery. |
| Tiiny.host | Static hosting; no public listing. |
| Glide | No-code, not AI-generated; templates only. |
| Durable | /made-with-durable has no outbound site links in its HTML; it is an AI *website* builder (template generation), not vibe coding. |
| Softgen | sitemap.xml returns 500 and is empty. |
| Create.xyz | Now anything.com (already covered). |
| Atoms (atoms.dev, formerly MGX) | `/discover` is client-rendered (Nuxt); only about 11 projects are in the sitemap; the API is disallowed. Too small. |
| MiniMax Agent, vibes.diy, HeyBoss, Rork, a0.dev, Trickle, Riff (Databutton), Hatch | Sitemaps list only marketing, docs, use-case or template pages; no user-app listing. |
| Vibecode app (vibecodeapp.com/discover) | 668 "idea / plan / prompt" pages for mobile apps, not apps. |
| Wegic | `/inspiration` pages are SEO articles; `*/website-cases/` is disallowed. |
| Lazy AI (getlazy.ai) | Unreachable. |
| Wix / Framer AI galleries | Not pursued: their galleries do not specifically list AI-generated sites (per brief). |

## Live test summary (scratch archive, limit 20)

| Source | Listing size | Tested | Eligible | Live (HTTP 200) | Notes |
|---|---|---|---|---|---|
| sitemap:manus_space | 4,314 | 20 | 20 | 20/20 | 1 request |
| sitemap:manus_directory | 622 | 20 | 20 | 18/20 (2 redirect-chain errors in curl) | custom domains |
| gallery:rosebud_games | 830 | 20 | 20 | 20/20 (page = app) | |
| gallery:spawn_games | 7,764 | 40 (2 runs) | 16/20, then 20/20 after the parser fix | 20/20 | `n_versions` 1–15 in test, 153 on a probed popular game |
| gallery:blink_projects | 467,425 | 80 + 41 manual | 0 | 0/101 production | disabled |

## Inclusion check (INCLUSION.md, D-032), 2026-12-10

The PI approved browser access for YouWare and Genspark, on condition that a plain JS challenge
passes on its own and that no CAPTCHA or Turnstile is ever solved. Both were loaded in Playwright
Chromium with `config.USER_AGENT` (desktop Chrome UA plus our research suffix): headless, headed,
and `channel="chrome"`. Pages were spaced at least 3 s apart.

### YouWare: **does not qualify; not built**
- **Access:** www.youware.com pages and sitemap.xml pass the Cloudflare JS challenge headless with
  no interaction. robots.txt disallows `/api/`, `/sso`, `/editor`, `/profile`, `/create-from`,
  `/batch-remix` and `/ready`.
- **Listing:**
  - The sitemap (3,252 URLs) has no project pages, only marketing, features, blog and guides.
  - `/explore` server-renders **24** "trending" project records, with a `next_cursor`. Further
    pages and the category tabs are loaded by the client from `project/getProjects` under `/api/`,
    which robots.txt disallows.
  - `/project/<slug>` on www.youware.com returns a 404 page.
  - So a robots-compliant listing is only 24 items. No size estimate is possible beyond "large".
- **Records (24 inspected):**
  - Every record has `status: published`, `visibility: 0`, a live URL `https://<sub>-live.yw.app`,
    `view_count`, `remix_count`, `remix_from` (a remix provenance id), `source_type`, `tech_stack`
    (html or react), `project_version` (always 1, so not an effort signal) and the user's display
    name (which would not be stored).
  - Item types are web apps (AI image/chat tools), browser games, education pages and landing pages.
    "Presentation" is also a category, which would need an output-type filter.
- **IC1: mixed.** `source_type` is `user_create` (13), `remix` (4) or **`user_upload` (7)**.
  `user_upload` means the user uploaded their own HTML, so those items are not AI-built and would
  have to be excluded (`not_ai_generated`).
- **IC2:** fine for most items (web apps and games). Presentations would need the filter.
- **IC3: fails under our rules.**
  - The public live URL `<sub>-live.yw.app` answers with 302 to `youware.app/project/<slug>`, then to
    `www.youware.com/sso?mode=ywid&redirect=…`.
  - `/sso` is **robots-disallowed**.
  - In headless Chromium, headed Chromium and the Chrome channel alike, that page stays on
    "Performing security verification" and ends in HTTP 403. The challenge does not complete on
    its own. Nothing was clicked or solved.
  - The only other route to the content is a signed, expiring embed host
    (`<project_id>--<expiry>--<sig>.app.yourware.app`) taken from the listing JSON. We treat it like
    Blink's preview token: we did not use it as an app URL and did not probe it further.
- **Verdict:**
  - A robots-compliant listing yields 24 items.
  - Their public URLs cannot be reached without passing a robots-disallowed SSO hop and a challenge
    that a normal browser does not clear on its own.
  - Revisit only if YouWare publishes a sitemap of projects or a robots-allowed public project URL.

### Genspark: **does not qualify (no gallery); not built**
- **Access:** sitemap.xml and the homepage pass the Cloudflare JS challenge headless with no
  interaction. Under `User-agent: *`, robots.txt disallows `/api`, `/user`, `/search`, `/login`,
  `/doc_agent` and `/agents?*id=*`.
- **Listing:**
  - The sitemap (3,074 URLs plus business, helpcenter, blog and genteam-guides sitemaps) holds only
    `/tools/*` SEO landing pages (286 in English), `/alternative/*`, help, blog and locale variants.
  - There are no user outputs, `/agents` share pages or hosted-site links.
  - `/explore`, `/gallery` and `/community` return 404 "This page isn't here" in a browser. The
    earlier 403 was the challenge page shown on top of a 404.
  - The homepage and `/tools/ai-app-builder` link to no user-made sites.
- **IC2 note:** Genspark's outputs are mostly slides, documents, images, podcasts and agent replays.
  Even with a listing, it would need the `not_web_output` filter.
- **Verdict:** no public listing of user-made web outputs exists. Nothing to build.

### Earlier batch-C sources: one-line verdicts
- **sitemap:manus_space: include.**
  - IC1 strong: the builder's own deploy domain.
  - IC2: in the 20-site test all were web pages or apps (menus, tools, landing pages, a few
    personal pages, type "personal page").
  - IC3: 20/20 reached without login.
  - Any deck-like pages are left to the capture-stage and Phase-2 IC2 checks.
- **sitemap:manus_directory: include.**
  - IC1 strong: the builder's own listing.
  - IC2: business and personal websites.
  - IC3: 18/20 returned 200; the other 2 are redirect chains to a live domain.
- **gallery:rosebud_games: include, type "game".**
  - IC1 strong: the builder's listing; template provenance where available.
  - IC2: browser games, with the game page as the app.
  - IC3: 20/20 public.
- **gallery:spawn_games: include, type "game".**
  - IC1 strong: the builder's listing.
  - IC2: browser games.
  - IC3: 20/20 public.
- **gallery:blink_projects: excluded (IC3),** as already recorded in INCLUSION.md: the public pages
  lead only to owner-only previews.
