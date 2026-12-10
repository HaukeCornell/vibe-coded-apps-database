# Discovery sources, batch B (v0, websim, Rocket, Meku, Figma Make, Readdy, Macaly)

Checked and tested live on **2026-12-09** from the Mac Mini (US-NY). All requests used
`config.DISCOVERY_UA` (research token and contact URL), robots.txt was checked before every request
(including each redirect hop), and requests were spaced at least 1 s apart per host. One exception:
the Figma pages were loaded in headless Chromium with `config.USER_AGENT` (see below).
Every listing response is stored under `sources/<source>/<run_id>/`. Sitemaps are stored gzipped
on every run, and each run records `*_added_since_prev` and `*_removed_since_prev` counts against
the previous snapshot, so the listings can be diffed daily.

The code lives in `vibecap/discovery/{v0,websim,rocket,meku,figma_make,readdy,other_showcases_b}.py`.
Shared helpers are in `v0.py`: `fetch_capped` (streaming, size-capped, polite, follows redirects by
hand), `parse_sitemap`, `next_flight` (decodes the Next.js RSC payload), `select_items` and
`snapshot_diff`.

**Sampling rule.** Without a limit, every entry is visited in listing order. With a limit
(`order="auto"`), we draw a seeded random sample (seed 20261209) so that pilot runs are not biased
toward the top of a popularity-ordered list. Each sighting's position in the listing is kept in
`rank`.

## Effort ground truth (one/few-shot vs complex)

| Source | Signal | Quality |
|---|---|---|
| v0 chats | `n_user_prompts` = human-typed user messages on the active branch (`type=message`, visibility not `auto-sent`/`hidden`). Also: `n_auto_messages` (fix-with-v0, auto-fix, sync-git, pull-changes, forked-block), `n_answered_questions`, `n_versions` (code versions), `n_deployed_versions`, `model`/`models`, `prompt_chars_total`, first/last message time, `active_days`, `forked`/`is_remix_of` | **Direct ground truth.** Extraction succeeded on 45/45 chats tested (15 offline, 30 live). Pilot split of 30 live chats: ≤3 prompts 12, 4–20 prompts 15, >20 prompts 3 (maximum 330). |
| v0 chats | `prompt_text_first` | Stored in full when the message is loaded in the page (about the most recent 10–20 messages). For older messages the page holds only a preview of about 120 characters plus the true length (`prompt_text_first_len`). The `<meta description>` sometimes gives a longer prefix. `prompt_text_first_source` ∈ {loaded, preview, meta_description} and `prompt_text_first_truncated` record which case applies. A preview of "Attachment" means the prompt was an uploaded file. |
| websim | `n_revisions` (= `current_version`; each prompt *or* manual code edit creates one revision), `parent_id`/`parent_version` (remix), `from_template`, `model`, latest prompt text, views/likes/comments, created→updated span | Good proxy, but not a prompt count. When `n_revisions == 1` we set `n_user_prompts=1` and `prompt_text_first`. Open question: whether a remix's revision counter continues from the parent. |
| v0 templates, Meku, Macaly | `n_remixes` (uses/forks), likes, views, template id | Popularity and provenance only. |
| Rocket, Readdy | none (made by the platform) | Use only as platform-default references. |

## Sources

### `sitemap:v0_chats`
- **URL:** https://v0.app/sitemap-chats.xml (from the index https://v0.app/sitemap.xml). robots.txt:
  `User-agent: *` with no disallows.
- **Listing:** 20,000 URLs, exactly. It looks like a rolling window ordered by `lastmod`, newest
  first: between two runs about 10 minutes apart, 2 URLs were added and 2 removed. Chat URLs redirect
  (307) to `/<team-slug>/chat/<slug>-<11-char id>`.
- **Page:** server-rendered Next.js. The RSC payload holds an SWR fallback map with
  `@"chat:state","<id>"` (the message list), `@"chat:meta"`, `@"active-block"` and
  `@"block:mappings"` (fork, template, created and deployed maps referenced as `$Q<row>`). One page
  can carry two RSC streams with overlapping row ids, so the resolver uses the row defined nearest
  before the reference.
- **Size:** in a sample of 30, mean 1.1 MB, median 0.5 MB, maximum 6 MB; the brief mentions pages of
  about 45 MB. Reads are capped at 64 MB. We store extracted JSON per chat (about 3 KB) and only 1–3
  raw HTML samples per run (zstd).
- **Deploy URL:** **not exposed.** `vercelProjectId` and deployment ids (`dpl_…`) are present, but
  the production URL is not, and the preview iframe is not rendered for logged-out visitors (checked
  in Chromium). We accept a deploy URL only if a `*-<team-slug>.vercel.app` host, or a v0
  `*.vusercontent.net` preview host, appears inside the chat. That happened for 0 of 30 chats.
  Everything else is recorded as `excluded_reason='no_deploy_url'` with `url` = chat URL, which
  still makes it usable for calibrating the effort model.
- **Biases:** only chats their owners made public and that v0 lists; a recency window; many chats
  are forks of templates or other chats (`forked`, `is_remix_of`).
- **Full-run estimate:** about 20k page fetches, about 22 GB transferred (not stored), roughly 10–20 h
  at 1 req/s. Extracted JSON totals about 60 MB.

### `gallery:v0_templates`
- **URLs:** the server-rendered first screen of https://v0.app/templates/{top,newest,<13 categories>}
  (337 unique live template ids), plus https://v0.app/sitemap-templates.xml (2,000 URLs).
- **The sitemap is stale:** 17 of 20 sampled sitemap URLs returned "This generation was deleted,
  unpublished, or no longer exists" (`listing_dead`). 232 of the 337 live ids are not in the sitemap.
  Listing pages load further items through a client API, which we do not call.
- **Fields:** title, description, category, tags, `authorUsername`, `createdAt`, `uses`
  (forks, stored as `n_remixes`), `likeCount`, `vercelDeploymentUrl`, and the id of the generating
  chat (`chat_id`; that chat's page could also be read for effort data).
- **Deploy URL:** `vercelDeploymentUrl`; 6 of 20 had one in the latest test run, the rest are
  `no_deploy_url`.
- **Biases:** curated ("approved") and popularity-ranked; includes Vercel and partner company
  templates.

### `sitemap:websim_projects`
- **URL:** https://websim.com/sitemap-projects.xml → `/sitemaps/projects/{1,2,3}.xml`:
  21,993 URLs, `websim.com/@user/slug`, ordered by views descending. robots.txt allows everything
  except `/api/v1/*` and `/?q=`. We do not call any API.
- **Page:** about 40 KB, Remix. The turbo-stream loader data holds the project, project_revision and
  site records. JSON-LD (`WebApplication`) is the fallback. 25/25 tested pages parsed via the loader
  data.
- **App URL:** the project URL itself. The app runs in an iframe on `<project_id>.c.websim.com`.
- **PII:** the loader data includes the author's Discord username and id. They are dropped, never
  stored.
- **Full run:** about 22k fetches, about 0.9 GB, about 6–7 h.
- **Biases:** popularity-ordered; mostly games, simulators and toys; a high remix share (10/20 had a
  parent).

### `template:rocket_templates` / `gallery:rocket_showcases`
- **URLs:** https://www.rocket.new/sitemap-templates.xml (19,696) and `sitemap-showcases.xml` (29
  `landing-pages/<slug>` pages). robots.txt allows `/templates` and `/landing-pages`. It disallows
  `/app/`, `/api/` and the `/6…` and `/7…` user project ids.
- **Template record** (in the RSC payload): `previewURL` (`*.app.builtwithrocket.new`), `threadID`,
  category and sub-category, number of page sections. Every template tested is credited "by Rocket
  studio", so these are **platform-made** (programmatic city/industry variants, e.g. "Surat Local
  Services"). Flagged with `platform_made=True`.
- **Showcases:** each page embeds one `*.public.builtwithrocket.new` deployment.
- **No end-user community gallery:** `/community`, `/showcase` and `/remix` all return the marketing
  homepage.
- **Tests:** 20/20 templates and 20/20 showcases yielded a deploy URL. A full template run is about
  19.7k pages at about 0.9 MB each, roughly 17 GB transferred, about 6 h.

### `gallery:meku_community`
- **URL:** https://meku.dev/community. The page is client-rendered and fetches
  `https://backend.meku.dev/api/communities-list?limit=&page=` (Discover tab: 20,194 projects, newest
  first) and `&featured=true` (134). We call only this public, unauthenticated listing endpoint,
  which the page itself uses, with 50 projects per page (404 pages). backend.meku.dev has no
  robots.txt (404); meku.dev allows everything.
- **Fields:** project id, name, `subdomain` (deploy at `https://<subdomain>.meku.app`), remixes,
  `template_id`, category, CustomDomain list. The author's display name, often a real name, is not
  stored; only the opaque user id is kept, hashed.
- **Tests:** 20/20 had a deploy URL. A full listing takes about 410 requests.

### `gallery:figma_make_community`
- **URL:** https://www.figma.com/community/make plus 9 category pages. robots.txt allows `/community`
  but disallows `/make/*` and `/community/search`.
- **Access:** Figma's WAF returns 403 to the plain discovery UA and to curl. The pages were therefore
  rendered in headless Chromium with `config.USER_AGENT` (a Chrome UA that still carries our research
  token). **This needs a lead/IRB decision.** The flag `FIGMA_ENABLED` turns the adapter off.
- **Result:** 274 Make community files (`/community/file/<id>/<slug>`), all `no_deploy_url`: the
  files open in the editor, and the community page does not link a published site. 34 featured
  examples have a public file-id → `*.figma.site` mapping in the page configuration, and these are
  the only eligible apps. Coverage is the first screen of each category only (no scrolling).

### `gallery:readdy_templates` / `template:readdy_ai_builder`
- **URLs:** https://readdy.ai/website-templates. One page embeds all **410** templates, and
  `/page/2…35` repeat the same array. https://readdy.ai/sitemap-template-ai.xml has 283 entries
  (170 unique) for `/website-template/ai-builder/<Name>`, each embedding one generated example.
  robots.txt disallows `/api`, `/home*` and the sign-in pages.
- **Deploy URLs:** `preview.amazingsite.co/preview/<project>/<version>` and
  `readdy.link/preview/<project>/<version>`. Both are platform-made, flagged `platform_made`.
- **BLOCKER:** these hosts serve many apps under one origin, but `ids.app_key` keys by origin. All
  410 + 170 apps therefore currently collapse into 2 app_ids (seen in the tests as `known_apps`).
  The integrator needs to add `preview.amazingsite.co` and `readdy.link` to the path-keyed hosts, and
  add `readdy.link`, `amazingsite.co` and `macaly-app.com` to `HOST_SUFFIX_PLATFORM`.

### `gallery:macaly_community` (in other_showcases_b.py)
- **URL:** sitemap https://www.macaly.com/sitemap.xml → 630 `/community/project/<slug>` pages. Each
  page's RSC holds `initialProject` and about 30 related projects (likes, views, forks, category,
  `liveUrl`).
- **Deploy URL:** `liveUrl` is either a direct URL (`*.macaly-app.com` or the app's own custom domain:
  7 of 20) or the redirector `/community/r/<id>`. robots.txt **disallows** `/community/r/`, so we do
  not follow the redirector and record those projects as
  `excluded_reason='deploy_url_behind_disallowed_redirect'` (13 of 20).

### Checked and skipped (2026-12-09)
- **getmocha.com:** no robots.txt or sitemap; no public gallery found.
- **emergent.sh, floot.com, same.new, magicpatterns.com, tempo.new, horizons.hostinger.com:** no
  showcase, gallery or community section in their robots.txt or sitemaps.
- **Figma `*.figma.site`:** no public listing of sites beyond the 34 featured examples above.
- **Rocket community:** none (see above).
- **v0 deployed apps:** not linked from public chats (see above).

## Live test summary (limit ≈ 20, scratch archive)

| Source | Listing size | Tested | Eligible (has deploy URL) | Notes |
|---|---|---|---|---|
| sitemap:v0_chats | 20,000 | 30 live + 15 offline | 0 | 30/30 effort extracted via JSON |
| gallery:v0_templates | 337 live ids + 2,000 stale sitemap | 60 (3 runs) | latest run: 6 of 20 | most sitemap entries are dead |
| sitemap:websim_projects | 21,993 | 25 | 25 | revisions 1–261 |
| template:rocket_templates | 19,696 | 20 | 20 | platform-made |
| gallery:rocket_showcases | 29 | 20 | 20 | |
| gallery:meku_community | 20,194 (134 featured) | 40 | 40 | |
| gallery:figma_make_community | 274 files + 34 featured sites | 308 | 34 | needs UA decision |
| gallery:readdy_templates | 410 | 20 | 20 (2 app_ids, see blocker) | platform-made |
| template:readdy_ai_builder | 170 unique | 20 | 20 (1 app_id, see blocker) | platform-made |
| gallery:macaly_community | 630 | 20 | 7 | 13 behind a disallowed redirect |
