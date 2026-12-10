# Community aggregators, AI-builder hubs and hackathon galleries (galleries_d)

Checked: 2026-12-10, from the Mac Mini (US-NY). Code: `pipeline/vibecap/discovery/community_d.py` (`ADAPTERS` dict, registered as module `community_d`).
Every adapter runs inside `provenance.run` via `run_adapter` and saves each raw listing/detail response under `sources/<source>/<run_id>/`.
All adapters accept options with `vibecap discover <SOURCE> --opt key=value`.

Rules applied: public pages and documented public APIs only; no login, no tokens, no back-office APIs; robots.txt checked for every URL (`ctx.http`); ≥1 s between requests per host; author handles only as salted hashes (`author_hash`); no names, emails or contact data in `meta`.

Shared conventions in this module:
- `platform` is set **only for hosted AI app builders** (Lovable, Bolt, v0, Replit, Base44, DeepSite, AnyCoder, Chef, ...), either by deploy host (`platform_basis=host`) or by a single builder named in the listing's own tool field/tag (`built_with_tag`, `jam_made_with_field`, `directory_tag`, `builder_tag`). If two builders are named, `platform` stays empty.
- AI coding agents/IDEs/assistants (Cursor, Claude Code, Codex, Windsurf, Copilot, Kiro, Devin, Antigravity, Gemini, ChatGPT...) never set `platform`; they go to `meta.ai_tools` (normalised list, same vocabulary for every source).
- `meta.vibe_basis` records *why* the item counts as vibe-coded: `jam_rule_ai_written_code`, `builder_tag:<tag>`, `directory_claim`, or the hackathon theme (`vibe_coding_hackathon`, `builder_cobranded_hackathon`, `ai_ide_hackathon`).

## Sources

### `gallery:vibejam` — Vibe Jam (levelsio's vibe-coding game jam)

| | |
|---|---|
| URL | https://vibejam.com (2026, current); https://vibejam.com/2025/ (2025 archive; formerly jam.pieter.com / vibej.am) |
| Listing | The site embeds each year's full entry list as JSON (`window.__VIBEJAM_..._GAMES__`, inline for 2025, in `/2026/cache/games-<hash>.js` for the current jam). Years discovered from the documented public JSON API `/api` (no auth, CORS open, 60 req/min; described in `/llms.txt`). **4 requests per full run.** |
| Size | **2,028** entries (2025: 1,083, 632 still up per organiser; 2026: 945, 826 up). 2,022 parsed with a URL |
| Fields | game URL, title, pitch, genre, engine (mostly ThreeJS), multiplayer/mobile flags, `made_with` (self-declared tools, 2026 and part of 2025), `ai_written` (self-declared), organiser's `is_up` check, final rank/award (2026), submission timestamp, X handle (hashed), inspiration text (excerpt) |
| Effort signals | `final_rank`, `award`, `multiplayer`, `engine`, `made_with` tool mix, inspiration text; all entries are jam builds (days, not minutes) |
| Attribution | **Jam rule**: ≥80% (2025) / ≥90% (2026) of code AI-written ("vibe coding game jam"). Tool from `made_with`: Claude Code 359, Cursor 209, Codex 182, Antigravity 49, Bolt 16, Lovable 13... `platform` set for 161 of 2,022 (websim 84, replit 27, lovable 22, bolt 17, rosebud 8, base44 2) by host or made_with |
| robots / ToS | robots.txt 404 (allow all). The API/MCP are offered explicitly for reuse. No ToS bot clause found |
| Biases | Games only (browser 3D), indie-hacker/X community, prize- and audience-driven; many custom domains and vercel/netlify hosts; AI-IDE-built rather than app-builder-built |

### `gallery:hf_deepsite` — Hugging Face Spaces made with DeepSite

| | |
|---|---|
| URL | https://huggingface.co/api/spaces?filter=deepsite-v3 (and `deepsite-v4`) |
| What | DeepSite (https://huggingface.co/deepsite) is HF's prompt-to-website builder. On publish it creates a **static** Space whose README carries the tag `deepsite-v3`/`v4` and "This project was created with DeepSite"; the site is served at `https://<owner>-<name>.static.hf.space/` |
| Listing | Public, documented Hub API (no token), 1,000 spaces/page, cursor pagination via `Link` header, `full=true` for card data, git sha and file list. ~180 requests for a full listing. `--opt order=oldest|newest|likes|trending` (default oldest) |
| Size | **~164,800 (v3) + ~16,900 (v4)** spaces at check, >99.9% `sdk=static`. (`deepsite`, `deepsite-v2` tags: 0) |
| Fields | space id, owner (hashed), title, short description, likes, trendingScore, createdAt, lastModified, git sha, file list (n_files) |
| Effort signals | `n_files` (single index.html vs multi-file components), `last_modified` vs `created_at` (edited after generation), `n_likes`, duplicate status |
| Attribution | **Builder-written tag** (strong; tag is added by DeepSite, though a user could edit README) |
| Exclusions (recorded, not dropped) | `not_for_all_audiences` (HF's NSFW tag); `suspected_adult_content` (adult keywords in id/title — a large cluster of cloned "uncensored image-to-video"/porn spaces exists, especially in recent months); `duplicate_of_listed_space`: Duplicated Spaces keep the source commit sha, so with `order=oldest` the first space per sha is kept and later identical copies are excluded with `meta.is_remix_of` |
| Live rate (test) | 11/11 included spaces returned 200 (newest-20 test; 9 of 20 excluded as adult/NSFW). Oldest-3,000 sample: 0.3% excluded |
| robots / ToS | huggingface.co robots allow all; HF ToS (effective 2022-09-15) has no automated-access clause; Hub API is the official access route |
| Biases | One-shot single-page sites dominate; heavy clone chains; hobbyist and global (many non-English) audience; SEO/"unblocked games" spam |

### `gallery:hf_anycoder` — Hugging Face Spaces made with AnyCoder

| | |
|---|---|
| URL | https://huggingface.co/api/spaces?filter=anycoder |
| What | AnyCoder (Space `akhaliq/anycoder`) generates apps from prompts and deploys them as Spaces tagged `anycoder` |
| Size | **~8,900**: static 7,371, docker 698 (incl. React builds), gradio 801, streamlit 2 |
| Exclusions | as DeepSite, plus gradio/streamlit spaces recorded as `stock_framework_ui` (their UI is the framework's stock chrome, not AI-designed; ~16% in a 3,000 sample) unless `--opt include_stock_ui=true` |
| Live rate (test) | 15/17 (one 503 sleeping streamlit, one 206) |
| Attribution | Builder-written tag |
| Biases | ML-demo genre (transformers.js model playgrounds), a large share created by AnyCoder's own author; docker/gradio spaces sleep when idle |

### `gallery:vibeapps_dev` — Vibe Apps

| | |
|---|---|
| URL | https://vibeapps.dev (catalogue: https://vibeapps.dev/vibeapps.md) |
| Listing | One request: the public markdown catalogue the site publishes for agents (advertised in robots.txt and llms.txt). Newest first |
| Size | **2,000** approved apps (site excludes hidden/spam; the number is exactly 2,000 so it may be a cap — re-check before production) |
| Fields | title, tagline, live URL, GitHub URL, tags, votes ("vibes"). Per-app `/md/<slug>.md` has long description and a "By:" name — not fetched (personal names) |
| Effort signals | tags with hackathon names (`allgashackathon`, `ycgrowthhackathon`, `Consumer Mobile Hackathon`), repo link (→ GitHub commit analysis), votes |
| Attribution | Directory framing only ("apps built with Convex, vibe coding, and modern AI tools"); `platform` by host or single builder tag: 20 of 2,000 (chef 10, lovable 5, replit 2, bolt/macaly/manus 1). Tool tags: codex 121, cursor 90, claude 43 |
| Live rate (test) | 12/15 included (2 DNS failures, 1 402); 96/2,000 excluded `no_web_app_link` (repo/store/video/vercel dashboard links) |
| robots / ToS | robots allows all (incl. AI crawlers); no ToS bot clause found |
| Biases | Convex/TanStack stack and Convex-sponsored hackathons; some SEO self-promotion of ordinary SaaS that is not evidently vibe-coded. Treat as weak provenance |

### `gallery:vibcod_dev` — vibcod.dev

| | |
|---|---|
| URL | https://vibcod.dev ("the library of vibe-coded software") |
| Listing | `/sitemap.xml` → `/projects/<slug>` (server-rendered); 1 request per project |
| Size | **91** projects |
| Fields | visit link, title, subtitle, category, "shipped N ago", **self-reported lines of code and build time**, stack pills, **"llms used"**, license, clicks/views/votes. Submitter name not stored |
| Attribution | Directory claim + self-reported LLMs (claude 32, claude_code 18, codex 18, chatgpt 15, cursor 11); `platform` set for 2 |
| Live rate (test) | 20/20 |
| robots | disallows only /admin, /api |
| Biases | Tiny, curated, developer-oriented; several entries link GitHub only (excluded `no_web_app_link`) |

### Devpost hackathons (`gallery:devpost_vibe_coding`, `gallery:devpost_builder_more`, `gallery:devpost_ai_ide`)

Found via Devpost's public hackathon search (`devpost.com/api/hackathons?search=<kw>&status[]=ended`, the JSON behind https://devpost.com/hackathons) for lovable, bolt, v0, base44, replit, cursor, windsurf, claude code, vibe coding, vibecoding, vibeathon, vibe, ai builder: **387 ended events**. Events already in lovable.py / bolt.py / base44.py / replit.py / other_showcases_a.py were dropped. For the ~190 plausible ones the overview page (tool mentions, "must/required" rule sentences) and gallery size were probed, then the lists were cut **by hand**. Parsing, link classification and effort meta reuse `other_showcases_a.devpost_discover` unchanged (24 projects/gallery page + 1 request per project); `community_d` adds `meta.ai_tools` from "Built with" tags and a single-builder-tag platform. `--opt events=<sub1,sub2>` restricts a run to some events (testing).

| Source | Events | Est. projects | Attribution / vibe basis |
|---|---|---|---|
| **`gallery:devpost_vibe_coding`** | 20 events whose title or rules name vibe coding: Maximally Vibe-a-thon (~216), Mind the Product "Everyone Ships Now" (~312; promotes Lovable/Bolt/v0/Replit), HACK THE VIBE (~120), AETHRA Global Vibeathon, Nerdearla Vibeathons 2025/2026 and "by Devin", Unfair Weekend / ISM Student Vibecoding, Good Vibes, VibeHack London, AI Tinkerers Vibe Code-a-thon, Eh-I Summer Vibe, vibe coder hackathon, Plastic x Flowglad, Lehigh, SLL, Vibe The Code, Vibe Coding Arena, Vibe Coding Hackathon | **~1,500** | Theme (`vibe_basis=vibe_coding_hackathon`); no tool required, so `platform` only by host or a single builder tag |
| **`gallery:devpost_builder_more`** | Title names a builder or rules require it: **Single Shot Hackathon by Berrry.app** (~48; *apps must be generated from a single prompt* — one-shot ground truth; deploys on `*.berrry.app`, added to `HOST_SUFFIX_PLATFORM`), **Plotly Analytics Vibe-a-Thon** (~144; Plotly Studio AI app, deployed on `*.plotly.app`), HackDKU 2026 and Hack For Humanity Taipei (Lovable required), UXC NYU Fall Design-a-thon (Base44 required), Hack The Nest (Base44 co-branded, not required), Pulse AI NYC Vol.5 "v0 by Vercel" and NYU DSC x Pulse (v0 required), VibeFlow x LovHack (VibeFlow required) | **~440** | `hackathon_rule` where required (checked on the event page), else host/tag |
| **`gallery:devpost_ai_ide`** | Kiroween (~770; Kiro required, "vibe coding, agent hooks, specs"), Devpost "Build With AI: Basics" (~1,100; built in a coding agent with Devpost's skill pack, planning docs in repo), "Learning Hackathon: Spec Driven Development" (~144; Claude Code required), 6 Cursor hackathons (Malaysia x Anthropic, Vancouver, Toronto, D.C., Sudbury, ZOOTech), USC Build with Trae | **~2,330** | AI-assisted (`vibe_basis=ai_ide_hackathon`); tool in `meta.hackathon_platform`; platform never from the event |

Fields/effort signals: as galleries_a (Built-with tags, write-up length, self-reported prompt counts, team size, winner/awards, likes, repo links) plus `ai_tools`.
robots: devpost.com allows all. **ToS: §4 of Devpost's terms (updated 2025-12-05) prohibits automated access/scraping — see PI questions.**
Test (limit 20, first event of each list; plus Berrry/Plotly/VibeFlow by `events=`): vibe 14/20 with a web link, 11/14 live; builder 28/28 with link, 26/28 live (Berrry 20/20); AI IDE 18/20 with link, 14/18 live.
Known issue: the "first non-repo link" rule sometimes picks a blog post (e.g. dev.to) or a raw IP; capture QA should drop those.
Skipped events (sponsor-only mentions, mobile, agent products, 0 public projects): see "Checked and skipped".

## Checked and skipped

| Candidate | Finding | Decision |
|---|---|---|
| **lablab.ai** | Rebranded to starfieldlabs.ai (lablab.ai 301s there). `sitemap-projects.xml` is **empty**; old project pages are not reachable; hackathon pages render submissions client-side from `/api/`, which robots.txt disallows. Only one relevant event ("Replit & Cursor Hackathon"). robots also carries Content-Signal `ai-train=no` | Skip (no public project listing) |
| **Product Hunt** | Plain HTTP gets a Cloudflare 403; outbound "Visit" links go through `/r/*`, which robots.txt disallows; the official API needs an OAuth token (login) and its terms restrict use; PH has no reliable built-with provenance | Skip |
| **Reddit** (r/lovable, r/boltnewbuilders, r/vibecoding...) | Only permitted route is the Data API with registered OAuth app and Reddit's developer terms (research use needs approval); posts link apps but attribution = poster's claim; usernames are personal data | Skip; would need PI/IRB decision and a Reddit API research approval |
| **itch.io "AI-assisted code"** | itch.io's mandatory AI-generation disclosure exposes ~101k **web** games "made with AI-assisted code" (`/games/platform-web/ai-code`). robots allows `/games/`; ToS has no bot clause (only "harvesting information about others"). But after a few requests itch.io serves a **Cloudflare JS challenge (403 "Just a moment")** to plain HTTP; listing would need the headless browser. Games are embedded via iframe from `html-classic.itch.zone`, so capture needs the iframe URL. "AI-assisted code" is broader than vibe coding | **Not implemented — PI decision** (large, clearly-attributed by creator disclosure, but behind a bot challenge) |
| vibeships.io | 403 and robots `Disallow: /` | Skip |
| speedruntoprod.com, vibecodingshowcase.com | Tiny client-rendered pages (≈3–5 KB shells), no sitemap; a few dozen entries | Skip (too small; would need browser) |
| builtwithpurevibes.com, madewithv0.com, builtwithreplit.com, madewithreplit.com, madewithbase44.com, madewithcursor.com, vibecodedapps.com, vibecoded.directory | Do not resolve | Skip |
| builtwithvibes.com, vibe.directory | Parked domains | Skip |
| shipped.club | Next.js boilerplate marketplace, not vibe-coding provenance | Skip |
| Indie Hackers products | No AI-tool/vibe provenance field; self-promotion | Skip |
| HF tags `vibe-coding` (14), `qwen-coder` (2), `deepsite`, `deepsite-v2` (0) | Too small / empty | Skip |
| Devpost "Claude Builder Club" hackathons (~20 events) | Theme is building *with the Claude API* (Claude inside the product), not AI-built apps | Skip (except Devpost's "Learning Hackathon: Spec Driven Development", which requires Claude Code: included in `devpost_ai_ide`) |
| RevenueCat Shipaton, Agentic Cinema, Slack/UiPath/Google agent hackathons | Matched keyword search only via sponsor tools; mobile apps or agent products; no vibe-coding rule | Skip |

## Open questions for the PI

1. **Devpost ToS** (updated 2025-12-05, §4) lists among prohibited conduct using "automated software, devices, scripts robots ... to access, 'scrape,' 'crawl' or 'spider' the Site, User Content". robots.txt allows all. This applies equally to the existing Devpost adapters (galleries_a). Needs an explicit decision (or permission from Devpost).
2. **Adult content on HF**: DeepSite has a large cloned adult cluster. Adapters record but exclude `not_for_all_audiences` and keyword hits; confirm that excluding (rather than capturing) them matches the IRB plan.
3. **HF scale**: ~182k DeepSite spaces. Listing is cheap (≈180 API calls); capture is not. Suggest a random or time-stratified sample (e.g. `--limit` with `order=oldest` gives the earliest months only — better to run the full listing and sample at capture time).
4. **itch.io** (see above): worth it only if browser-based listing of a Cloudflare-challenged site is acceptable.
5. **What counts as "vibe-coded"**: Vibe Jam and the AI-IDE hackathons are mostly Claude Code/Cursor/Codex builds, not hosted app builders. They are kept in separate sources so they can be included or dropped as a stratum.

## Test runs (scratch archive/work, 2026-12-10)

| SOURCE | Test | Included / sightings | Live (HTTP 200) of included, first 20 | Platform set | Full listing | Full-run cost |
|---|---|---|---|---|---|---|
| `gallery:vibejam` | full | 2,022 / 2,022 | 19/20 | 161 (host or made_with) | 2,028 | 4 requests |
| `gallery:hf_deepsite` | 20 newest; 3,000 oldest | 11/20; 2,990/3,000 | 11/11 | all (`deepsite`) | ~181.7k | ~180 API calls (~4 min) |
| `gallery:hf_anycoder` | 20; 3,000 | 17/20; 2,482/3,000 | 15/17 | all (`anycoder`) | ~8.9k | ~9 API calls |
| `gallery:vibeapps_dev` | full | 1,904 / 2,000 | 12/15 | 20 | 2,000 | 1 request |
| `gallery:vibcod_dev` | full | 87 / 91 | 20/20 | 2 | 91 | ~92 requests |
| `gallery:devpost_vibe_coding` | 20 | 14/20 | 11/14 | 2 (tag) | ~1,500 | ~1,560 requests (~30 min) |
| `gallery:devpost_builder_more` | 20 + 8 | 28/28 | 26/28 | all (host/rule) | ~440 | ~460 requests (~9 min) |
| `gallery:devpost_ai_ide` | 20 | 18/20 | 14/18 | 0 | ~2,330 | ~2,430 requests (~45 min) |

Supporting edits: `registry.MODULES` += `community_d`; `ids.HOST_SUFFIX_PLATFORM` += `berrry.app: berrry`, `hf.space: None` (generic); path-keyed listing hosts += `vibejam.com`, `vibeapps.dev`, `vibcod.dev`, `huggingface.co` (only appear in excluded sightings).
