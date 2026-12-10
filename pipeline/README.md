# vibecap

`vibecap` is the pipeline that discovers, samples, archives and catalogues deployed vibe-coded web
apps for the Cornell HCI "collateral values" study. The design contract is in [DESIGN.md](DESIGN.md).
The methods documentation for the paper is in [../docs/methodology/](../docs/methodology/README.md).

## Setup

```bash
cd pipeline
export PATH=$HOME/.local/bin:$PATH            # node 22, docker (colima), uv, gh
~/.local/bin/uv pip install --python .venv/bin/python -e .
.venv/bin/vibecap info                        # paths, config hash, git state
```

Bulk data goes to `VIBECAP_ARCHIVE`, which defaults to the encrypted sparsebundle at
`/Volumes/VibeArchive/vibe-dataset`. State goes to `VIBECAP_WORK`, which defaults to
`~/vibe-dataset-work` on the SSD.

**When testing, always point both at scratch paths:**

```bash
export VIBECAP_ARCHIVE=/tmp/…/archive VIBECAP_WORK=/tmp/…/work
```

## Pilot workflow

```bash
vibecap sources                               # which adapters load
vibecap discover all --limit 20               # smoke test; drop --limit for the real run
vibecap discover gallery:lovable_templates    # one SOURCE, or a module name such as `lovable`
vibecap frame stats                           # frame: per source / platform / exclusions

vibecap sample pilot --name pilot-500 --seed 20261209 --dry-run   # inspect the allocation
vibecap sample pilot --name pilot-500 --seed 20261209             # draw and record it (--replace to redraw)

vibecap capture --sample pilot-500 --concurrency 6 [--limit 20]   # WACZ + live instrumentation
vibecap lighthouse --sample pilot-500 --form-factor both         # a11y/best-practices/SEO, parallel
vibecap lighthouse --sample pilot-500 --perf                      # performance, strictly one at a time
vibecap effort --sample pilot-500                                 # build-effort proxy features

vibecap export                                # Parquet catalog + views.sql
vibecap report methods                        # docs/methodology/generated/ + fills METHODS.md
```

Every command except `sources`, `frame stats` and `info` runs inside a provenance run. Each run is
recorded in the `runs` table and in `<archive>/logs/runs.jsonl`, with its parameters, counts,
exclusion reasons, git commit and configuration hash.

## Sampling (pilot-500)

The design is in `samples/pilot-500.yaml`. `vibecap/sample.py` reads it and draws:

- **500 counted apps.**
  - galleries ≈ 60%: equal per platform, capped at 80 per platform;
  - legacy survivors ≈ 15%: proportional to platform;
  - GitHub-README repositories ≈ 15%: apps with effort ground truth first;
  - v0 chats with a deploy URL ≈ 10%.
- **Separate strata, not counted toward the 500:**
  - up to 60 platform-made or official templates, equal per platform (D-024);
  - about 50 controls.

How the draw works:
- Each app is assigned to exactly one stratum, by family priority.
- Within each stratum the draw is a seeded hash-rank draw: sha256(seed:app_id).
- Each app carries a weight N_h/n_h.
- Unfilled quota is reallocated deterministically.

The YAML file, the allocation and the member CSV are stored under `<archive>/sources/sample/<run_id>/`.

## Catalog

`vibecap export` writes hive-partitioned Parquet to `<archive>/catalog/` and generates a `views.sql`
there. The partitioned tables are:

- `apps`
- `discoveries`
- `samples`
- `captures`
- `capture_summary` (axe, Lighthouse, network, cookies, consent and fingerprint summaries)
- `effort_features`
- `runs`

`views.sql` defines these views:

| View | What it gives |
|---|---|
| `latest_capture` | The most recent capture of each app |
| `app_wide` | One wide row per app |
| `sample_members` | Sample members with their weights |
| `capture_outcomes` | Capture results by stratum |
| `source_yield` | What each discovery source produced |
| `multi_channel_apps` | Apps found through more than one channel |
| `effort_calibration` | Effort ground truth per app |
| `effort_bin(n)` | Macro that bins an effort count |

```bash
duckdb -init /Volumes/VibeArchive/vibe-dataset/catalog/views.sql
```

```python
from vibecap.catalog import open_catalog
con = open_catalog()
con.sql("select * from capture_outcomes").df()
```

## Gallery (browse the dataset)

```bash
.venv/bin/vibecap gallery build                 # all captured apps; --sample pilot-500 to restrict
open /Volumes/VibeArchive/vibe-dataset/gallery/index.html     # static: screenshots + metadata
.venv/bin/vibecap gallery serve                 # http://localhost:8765/gallery/  (adds replay)
```

`gallery build` refreshes the catalog, then writes `<archive>/gallery/`: `index.html`,
`data.js` (one record per app, latest capture) and `thumbs/`. It is rebuilt from scratch on
each run, except that existing thumbnails are reused. The page filters by platform, capture status, build-effort bin (from
`effort_calibration.n_prompts_est`), discovery source and sample, and sorts by Lighthouse,
axe, routes, words, JS size, prompts or defaults unchanged. Click a card for the detail view.
<kbd>←</kbd>/<kbd>→</kbd> step through the current selection, and `#app=<app_id>` links open an app directly.

The detail view shows:

- screenshots: desktop and mobile, full page and viewport, and JS off;
- how the app was found: sources, listing, description and first prompt;
- the build-effort ground truth and complexity proxies;
- a values snapshot: Lighthouse, axe, third-party hosts, cookies and consent;
- links to every derived file.

`gallery serve` serves the archive on **localhost only** and adds:

- **Replay archive:** the capture's WACZ in replayweb.page (npm `replaywebpage` 2.5.6, pinned
  in `package.json` and copied to `gallery/replay/`, so no CDN is used). It replays all captured pages, with
  the archive's own URL bar.
- **Archived HTML:** DOM snapshots (the `.html.zst` files, decompressed on the fly) and
  `raw.html`, all served with `Content-Security-Policy: sandbox`. Archived markup is shown inert:
  no scripts run and nothing is fetched from the live app.

### Sharing (D-036)

`gallery serve` requires sign-in by default. Accounts are per person:

```bash
.venv/bin/vibecap gallery user add jdoe --note "Collaborator, Univ X"   # prints a password once
.venv/bin/vibecap gallery user list
.venv/bin/vibecap gallery user remove jdoe                             # revokes at once
tailscale funnel --bg 8765          # public HTTPS at the Mac mini's ts.net name (sign-in still required)
tailscale funnel --https=443 off    # stop sharing
```

- Only `/gallery/` and `/captures/` are served.
- robots.txt disallows all, and every response sends `noindex`.
- Failed logins are throttled.
- Logins, downloads and replay opens are logged to `<WORK_ROOT>/logs/gallery_access.jsonl`.
- Signed-in users can download WACZ files per app and the Parquet catalog (`gallery/downloads/`).
- `--no-auth` is for this machine only: it refuses requests that arrive through a proxy or Funnel.

On the Mac mini a launchd agent (`edu.cornell.vibedataset.gallery`) keeps the server running.
It mounts the encrypted archive if needed and restarts the server if it exits. macOS does not let
background services read `~/Documents`, so the agent runs a separate copy of the package in
`~/vibe-dataset-work/gallery-venv`. After changing gallery code, refresh that copy and restart:

```bash
uv pip install --python ~/vibe-dataset-work/gallery-venv/bin/python --reinstall ./
launchctl kickstart -k gui/$(id -u)/edu.cornell.vibedataset.gallery
```

## Layout

```
vibecap/
  config.py ids.py state.py provenance.py     core (fixed interfaces)
  discovery/base.py registry.py <source>.py   adapters, lazily registered
  capture/  effort/                           capture worker, effort features
  sample.py catalog.py report.py cli.py
samples/   sampling designs (YAML)
notes/     per-module notes that feed docs/methodology/SOURCES.md
```
