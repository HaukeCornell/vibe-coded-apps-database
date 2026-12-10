# Integration and end-to-end test (2026-12-09)

Integrator: merged the six modules (galleries_a, galleries_b, github_legacy, capture, effort,
cli_catalog), fixed the interface mismatches and ran the whole pipeline end to end on scratch paths
only:

```
VIBECAP_ARCHIVE=/private/tmp/claude-502/s/453446472139/scratchpad/build/integ/archive
VIBECAP_WORK=/private/tmp/claude-502/s/453446472139/scratchpad/build/integ/work
```

Production paths (`/Volumes/VibeArchive/vibe-dataset`, `~/vibe-dataset-work`) and
`docs/methodology/generated/` were not touched. GitHub was authenticated through `gh` (5000 req/h).

## Changes made during integration

| File | Change | Why |
|---|---|---|
| `discovery/registry.py` | accept `ADAPTERS` as a dict `{source: adapter}` as well as a list | the six galleries_a modules use the dict form and loaded as `no_adapter` |
| `state.py` (core, interface unchanged) | `PRAGMA busy_timeout`; skip the WAL pragma when already WAL; retry schema setup on `locked` | parallel discovery processes failed instantly with `database is locked` while opening the DB (busy handler is not used for that step) |
| `discovery/base.py` (core, backward compatible) | commit after every sighting (was every 100); forward extra `run_adapter(**params)` to `adapter.discover(...)` | an open write transaction across slow, rate-limited fetches locked out other runs; adapter options (e.g. `enrich=True`) could not be passed |
| `ids.py` (core, interface unchanged) | path-keyed hosts: `preview.amazingsite.co`, `readdy.link`, `readdy.cc` (Readdy previews) and the listing hosts that only appear in excluded sightings (`devpost.com`, `figma.com`, `macaly.com`, `floot.com`, `anything.com`, `madewithlovable.com`, `madewithbolt.com`, `base44.com`, `rocket.new`, `meku.dev`); host suffixes `readdy.link`, `readdy.cc`, `amazingsite.co` → readdy, `macaly-app.com` → macaly | all Readdy apps collapsed into 1–2 app_ids; excluded listing rows collapsed into one "app" per listing host, which falsified flow-diagram counts |
| `cli.py` | `discover --opt key=value` (JSON-parsed adapter options); a module with several adapters continues after one fails; `capture` calls `capture_many(app_ids, concurrency, sample_name, force=recapture)` and prints a status tally; `lighthouse` calls `capture.lighthouse.run_many`, `--form-factor desktop|mobile|both`, file names match the capture module; new `frame rebuild [--yes]` | `capture_many` was being passed a list of dicts; lighthouse looked for a function that did not exist and the fallback wrote differently named files; `frame rebuild` re-keys discoveries after an `ids.py` rule change |
| `capture/lighthouse.py` | new `run_many(caps, perf, form_factor, concurrency, sample_name)` inside a provenance run (`kind=lighthouse`), records results in `meta.json` | CLI entry point |
| `capture/worker.py` | progress lines flushed | progress was invisible when stdout is redirected to a log |
| `catalog.py` | reads `lighthouse_perf_<ff>.json.zst` (and the old `<ff>_perf` name); Lighthouse mode from the report's `vibecap` block; fingerprint columns from the real keys (`platform_guess`, `frameworks`, `backends`, `analytics`, `generator`, `hosting`); `effort_calibration` view requires `n_bot_commits > 0` | names/keys guessed before the capture module existed |
| `sample.py` | ground truth = `n_user_prompts` present or `n_bot_commits > 0` | a repo with 0 platform-bot commits is an export; its history says nothing about prompting (github_legacy note) |
| `samples/pilot-500.yaml` | `templates` family: matches `template:*`, `gallery:lovable_templates`, `gallery:readdy_templates`; n=60 equal per platform instead of take-all (D-024) | Rocket alone lists ~19.7k platform-made templates |
| `samples/e2e-40.yaml` | new: scaled-down copy (target 40, 4 templates, 4 controls, gallery cap 3) | integration test only |
| `pyproject.toml` | `numpy>=2.0` declared (used directly by `effort/templates.py`) | was only present as a pandas dependency |
| `docs/methodology/SOURCES.md`, `DECISIONS.md` (D-024), `pipeline/README.md` | filled / updated | |

## What ran (all on 2026-12-09, scratch paths)

| Step | Command | Result | Wall time |
|---|---|---|---|
| sources | `vibecap sources` | 16 modules, **24 sources, all load** | – |
| discovery, galleries A | `vibecap discover <module> --limit 15` for lovable, bolt, base44, replit, other_showcases_a, anything | 12 sources, all `ok`, 15 sightings each | 0.5–76 s per source |
| discovery, galleries B | same for v0, websim, rocket, meku, figma_make, readdy, other_showcases_b | 10 sources, all `ok` | 6–80 s per source |
| GitHub | `discover github:readme_markers --limit 15 --opt enrich=true --opt readme_fallback=true` | 53 repos seen, 15 kept, 38 `no_deploy_url`; 3 of 15 with platform-bot commits | 4 min 8 s |
| legacy / controls | `discover legacy --limit 40`, `discover controls --limit 10` | 40 / 10 sightings | 0.2 s / 63 s |
| frame | `frame rebuild --yes`, `frame stats` | 410 sightings → **395 apps, 323 eligible** (10 controls); exclusions: no_deploy_url 40, no_web_app_link 18, disallowed redirect 8, no URL on listing 6 | – |
| sample | `sample pilot --name e2e-40 --design e2e-40` | 48 drawn (40 counted + 4 templates + 4 controls), 26 strata | <1 s |
| capture | `capture --sample e2e-40 --concurrency 4` | **48 attempts: 34 ok, 7 dead, 6 login_wall, 1 blocked, 0 error/partial** | 10 min 50 s |
| effort | `effort --sample e2e-40` | 34 feature rows, 0 errors | 10 s |
| Lighthouse (a11y/BP/SEO) | `lighthouse --sample e2e-40 --form-factor both --limit 5 --concurrency 4` | 10/10 reports | 45 s |
| Lighthouse (perf, serial) | `lighthouse --sample e2e-40 --perf --form-factor desktop --limit 2` | 2/2 reports | 22 s |
| export | `export` | 7 tables, views.sql | 0.4 s |
| report | `report methods --out <scratch> --methods-md <scratch copy>` | generated files written; METHODS.md markers filled except the `pilot_500_*` keys (no such sample in scratch) | 0.3 s |

Capture outcomes by platform: lovable 8/11 ok (2 `http_522_retryable` on old `gptengineer.run`
hosts, 1 login wall), v0 6/6, websim 2/2, meku 2/2, anything 2/2, macaly 2/2, bolt 2/2, rocket 2/4
(2 Rocket showcases genuinely 404), base44 1/3 (2 login walls), floot 0/2 (login wall, DNS dead),
replit 1/2, figma_make 1/2, readdy 0/1 (`robots_txt_disallow` on `readdy.cc`).

### Analysis check (DuckDB over the exported Parquet)

`from vibecap.catalog import open_catalog; con = open_catalog()` then plain SQL. All of these ran
without any reshaping:

```sql
-- per-platform frame and capture outcome
select platform, count(*) apps, count(*) filter (where eligible=1) eligible,
       count(capture_id) captured, count(*) filter (where capture_status='ok') ok
from app_wide group by 1 order by 2 desc;
-- median JS bytes / DOM nodes / visible words / routes (ok captures)
select platform, count(*) n, median(js_bytes), median(dom_nodes), median(words_visible), median(n_internal_routes)
from app_wide where capture_status='ok' group by 1;
-- axe violations by platform; most common rules
select platform, avg(axe_desktop_violation_rules), median(axe_desktop_violation_nodes), sum(axe_desktop_critical_rules>0)
from app_wide where capture_status='ok' group by 1;
select rule, count(*) from (select unnest(from_json(axe_desktop_violation_ids,'["VARCHAR"]')) rule
  from capture_summary where status='ok') group by 1 order by 2 desc;
-- weighted outcome per sampling family
select split_part(stratum,'/',1) family, capture_status, count(*), sum(weight) from sample_members group by all;
-- calibration set: ground truth joined to proxies
select * from effort_calibration c join app_wide w using (app_id) where w.capture_status='ok';
```

Examples from the test: median first-party JS on ok captures lovable 1.19 MB (n=8), v0 1.24 MB
(n=6); axe: `region` (20 apps) and `color-contrast` (19) are the most common violations; Lovable
apps averaged 4.1 violated rules, 4 of 8 with a critical one. (n is tiny: this only shows the
plumbing works.)

## Throughput and disk

- **Capture time per app** (from `captures.started_at/finished_at`): ok median 63 s, p90 101 s
  (median 2 pages captured); dead median 4 s (522s wait ~58 s); login wall ~6 s; robots-blocked 1 s.
- **Throughput:** 48 apps in 650 s at concurrency 4 = **~265 apps/h** with this mix (71 % ok).
  CPU averaged ~1 core (527 s user + 133 s sys), so the machine is not the bottleneck; the
  per-platform cap (2 concurrent) and site latency are. Estimate **~250–300 apps/h at
  concurrency 4, ~350–400/h at 6** for a gallery-heavy mix. The 610-app pilot (500 + 60 templates
  + 50 controls) therefore needs **~2–2.5 h** of capture.
- **Lighthouse:** a11y/BP/SEO for both presets ≈ 9 s per app at concurrency 4 (~400 apps/h);
  performance is serial, ≈ 11 s per preset run (~160 apps/h for desktop+mobile).
- **Disk per capture:** ok median **5.0 MB**, p90 **14.9 MB**, max 44.6 MB; WACZ is 81 % of ok
  bytes. Login wall ~0.8 MB, dead ~0.04 MB. Mean over all attempts 6.1 MB → the pilot is
  **~4 GB** on the archive volume.
- **Discovery costs (full listings, from the adapter notes):** WLH ~2.7 h, websim ~6–7 h,
  v0 chats 10–20 h and ~22 GB transfer, Rocket templates ~6 h and ~17 GB, Base44 templates ~21 min,
  Meku ~7 min, the rest minutes.

## Known issues (honest list)

1. **Two IRB/lead decisions are open and both adapters are ON by default:** Figma Make community
   (browser UA to get past Figma's WAF; `FIGMA_ENABLED`) and Anything (headless browser on a
   Vercel-bot-checkpointed site). The production commands below leave both out until decided.
2. **v0 chats give no deploy URL** (0/15 here, 0/30 before). They are calibration data only.
   The `v0_chats` family in pilot-500 is therefore filled by `gallery:devpost_v0` and
   `gallery:v0_templates` apps (platform v0, source `*v0*`), which is not what D-016 describes.
   Rename the family or change D-016 before the pilot.
3. **GitHub ground truth is thin:** 3 of 15 kept repos had platform-bot commits. `enrich` is off
   unless `--opt enrich=true` is passed. `github_effort` stores `n_bot_commits`,
   `n_lovable_edit_ids`, `n_bot_commits_substantive`, but no `n_user_prompts`; the effort agent's
   `effort.features.lovable_commit_effort()` (prompt episodes) is not wired into the GitHub adapter
   yet, and the two modules' Lovable prompt estimates (edit IDs vs episodes) have not been reconciled.
4. **Galleries-A `--limit` takes the top of the listing** (popularity/winners first), unlike the
   galleries-B adapters, which draw a seeded random subset. For the pilot, run the galleries-A
   sources without a limit.
5. **Platform from fingerprints is not written back:** `apps.platform` stays as the discovery
   source says (custom domains from GitHub/controls are `unknown`; showcase/hackathon claims are
   provisional). `capture_summary.fp_platform_guess` and `effort.fingerprint` have the evidence,
   but nothing reconciles it yet.
6. **Eligibility is decided by an app's first sighting** (`state.upsert_app` never flips
   `eligible`). An app first seen as excluded and later seen with a deploy URL stays ineligible.
   Rare (deploy hosts and listing hosts are now disjoint) but not impossible.
7. **Capture limitations** (from the capture note, unchanged): button-navigated SPAs give 1-page
   WACZs; no retry pass for `http_5xx_retryable` dead results or `partial`; not-found rules for
   GitHub Pages/Firebase/Render/Railway/Heroku/Surge/websim unverified; cookie-banner detection not
   validated on vibe-coded apps.
8. **Lighthouse is live only** (no replay mode, D-007).
9. **METHODS.md markers** are keyed to `pilot_500_*`; they only fill once the real pilot exists.
10. **Effort features:** template similarity has no real templates yet (synthetic Lovable blank
    only); v0/websim/Readdy/Rocket/Meku/… fingerprint rules untested on live apps.
11. `legacy --limit` takes the first rows of the CSV (Lovable only in the test); harmless for
    production, which runs it in full.
12. An old interrupted `github:readme_markers` run in the github_legacy scratch DB is still marked
    `running` (that DB is not used for production).

## Production pilot: exact command sequence

Run from `pipeline/` with the production paths (defaults), the LaCie volume mounted and `gh`
authenticated. Galleries A share devpost.com, so they run serially in one process; the other
groups may run in parallel in other terminals (the state DB now tolerates that).

```bash
cd ~/Documents/Github/vibe-coded-apps-database/pipeline
export PATH=$HOME/.local/bin:$PATH
unset VIBECAP_ARCHIVE VIBECAP_WORK            # production defaults
.venv/bin/vibecap info                        # check ARCHIVE_ROOT=/Volumes/VibeArchive/vibe-dataset
.venv/bin/vibecap sources                     # expect 24 sources

# 1. discovery (terminal A: galleries A, full listings, ~4 h; anything excluded pending decision)
for s in gallery:lovable_templates gallery:madewithlovable gallery:devpost_lovable \
         gallery:devpost_bolt_wlh gallery:madewithbolt gallery:base44_templates gallery:devpost_base44 \
         gallery:devpost_replit gallery:floot_showcase gallery:devpost_v0 gallery:devpost_figma_make; do
  .venv/bin/vibecap discover $s; done
# terminal B: galleries B (seeded random subsets for the very large listings; figma excluded pending decision)
.venv/bin/vibecap discover gallery:v0_templates
.venv/bin/vibecap discover sitemap:v0_chats --limit 1000          # calibration only (no deploy URLs)
.venv/bin/vibecap discover sitemap:websim_projects --limit 2000
.venv/bin/vibecap discover template:rocket_templates --limit 300
for s in gallery:rocket_showcases gallery:meku_community gallery:readdy_templates \
         template:readdy_ai_builder gallery:macaly_community; do .venv/bin/vibecap discover $s; done
# terminal C: repositories, legacy, controls
.venv/bin/vibecap discover legacy:repo_2025
.venv/bin/vibecap discover control:github_prechatgpt --limit 200
.venv/bin/vibecap discover github:readme_markers --limit 500 --opt enrich=true --opt readme_fallback=true
# (add --opt 'platforms=["lovable","v0","ai_studio","base44","figma_make","rocket","dyad","bolt"]' to include Bolt)

# 2. frame and sample
.venv/bin/vibecap frame stats
.venv/bin/vibecap sample pilot --name pilot-500 --seed 20261209 --dry-run
.venv/bin/vibecap sample pilot --name pilot-500 --seed 20261209

# 3. capture (~2–2.5 h), then retry anything that hit the hard timeout
.venv/bin/vibecap capture --sample pilot-500 --concurrency 6
.venv/bin/vibecap frame stats

# 4. measures
.venv/bin/vibecap effort --sample pilot-500
.venv/bin/vibecap lighthouse --sample pilot-500 --form-factor both --concurrency 4
.venv/bin/vibecap lighthouse --sample pilot-500 --perf --form-factor both      # serial, ~2.5–3 h for ~430 ok captures

# 5. catalog and methods numbers
.venv/bin/vibecap export
.venv/bin/vibecap report methods             # writes docs/methodology/generated/ and fills METHODS.md
```

`vibecap capture` is resumable: re-running it skips apps whose latest capture is final; add
`--recapture` to force. If `ids.py` rules change after discovery, run `vibecap frame rebuild --yes`
**before** sampling (it re-keys discoveries and rebuilds `apps`; samples and captures are not
rewritten).
