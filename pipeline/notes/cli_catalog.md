# Notes: CLI, sampler, catalog, methods report (module owner: cli_catalog)

Date checked: 2026-12-09. This note feeds the methods sections "Sampling", "Measurement
instruments" (catalog) and the provenance paragraph. It does not describe a discovery source:
these modules harvest nothing from the web themselves.

## What was built

| File | Purpose |
|---|---|
| `vibecap/cli.py` | Typer CLI. Commands: `sources`, `discover <source\|module\|all> [--limit]`, `frame stats`, `sample pilot`, `capture`, `lighthouse [--perf]`, `effort`, `export`, `report methods`, `info` |
| `vibecap/discovery/registry.py` | Lazy registry. `SOURCES` maps a name to an adapter; `get()`, `all_adapters()`, `module_status()`. Missing or broken modules are tolerated and reported as such |
| `vibecap/sample.py` + `samples/pilot-500.yaml` | Seeded stratified sampler |
| `vibecap/catalog.py` | Parquet export via DuckDB; `views.sql`; per-capture derived summaries; the `effort_features` state table |
| `vibecap/report.py` | Generates `docs/methodology/generated/*` from the state DB and fills the number markers in METHODS.md |
| `docs/methodology/{METHODS,DECISIONS,SOURCES,README}.md` | Methods documentation |

## Sampling design (pilot-500): what to say in the paper

- **Frame.** The frame is `apps` with `eligible=1`. An app's family is the first family in the YAML whose match rule it satisfies. The priority order is: templates, controls, v0_chats, github_readme, legacy, galleries.
  - So every app is in exactly one stratum, even when several channels found it.
  - An app that fails its family's `require` rule is excluded from the sample with a reason (e.g. `v0_chats:no_deploy_url`). It does not fall through to a later family. This avoids hidden double chances of selection.
- **Substrata.**

  | Family | Substratum | Allocation |
  |---|---|---|
  | galleries | platform | equal (round-robin), cap 80 per platform |
  | legacy | platform | proportional (D'Hondt) |
  | github_readme | ground truth present or not | ground-truth substratum filled first |
  | controls | source | equal |
  | templates | — | take all |

- **Quotas.** Family quotas are share × 500 by largest remainder. When a family's capacity is below its quota, the deficit goes to families with spare capacity by D'Hondt on their shares, ties broken by YAML order.
- **Draw.** Within a substratum, apps are ordered by sha256(`"{seed}:{app_id}"`) and the first n_h are taken. `draw_rank` is a global order over the sample by the same hash, so `capture --limit k` takes a random subset.
- **Weights.** `samples.weight` = N_h / n_h, relative to the discovered frame.
- **Audit trail.**
  - The `runs` row (kind `sample`) records the seed, the YAML content and its sha256, per-stratum counts and exclusions.
  - `<archive>/sources/sample/<run_id>/` holds `design.yaml`, `allocation.json` and `members.csv`.
- **Determinism.** Verified: redrawing with `--replace` and the same seed and frame gave an identical sample.

## Test results (scratch paths only)

**Fake frame.** 12 fake sources, 923 sightings, 922 unique apps (one cross-source overlap), 886 eligible.

**Sample.** `sample pilot` drew 562 apps: 500 counted, plus 12 templates and 50 controls.

| Family | Initial quota | Final quota |
|---|---|---|
| galleries | 300 | 295 (platform caps bound: Lovable 80/143, Bolt 80/115) |
| v0 | 50 | 40 (only 40 chats had a deploy URL) |
| github_readme | 75 | 83 (all 50 ground-truth apps, then 33 of 150 without) |
| legacy | 75 | 82 |

**Downstream steps.**
- 60 fake captures, with derived files in the formats DESIGN.md specifies.
- `effort` called the real `vibecap.effort.features.compute_features` and wrote 37 rows (ok + partial captures).
- `export` wrote 7 tables. All views query correctly; `effort_calibration` found 130 apps with ground truth.
- `report methods` filled 48 markers in a scratch copy of METHODS.md and wrote the flow diagram and tables.

**Live discovery.** `discover github_readme --limit 5` ran through the CLI on 2026-12-09. It produced 5 sightings and 5 new apps (Lovable, v0, AI Studio, Base44, Figma Make) from 25 repos seen. 20 repos were excluded as `no_deploy_url`. The run made 34 GitHub API calls and took about 9 minutes, because the unauthenticated limit was shared with other agents.

**Live Lighthouse fallback.** `lighthouse` on a one-app test sample (example.com) wrote `lighthouse_desktop.json.zst` (Lighthouse 13.7.0, mode live). `capture_summary` read it back: accessibility 0.96, best practices 1.0, SEO 0.8.

## Known gaps and biases to state

- The weights describe sampling from *our frame*, not from the population of vibe-coded apps.
- The gallery cap of 80 per platform over-samples small platforms relative to their share of the frame. This is intended: it gives platform comparisons enough apps. Weighted estimates must use the weights.
- "Prefer ground truth" in GitHub is done by stratification, not by biased selection inside a stratum, so the inclusion probabilities stay known.
- **The Lighthouse fallback runs live.** `vibecap lighthouse` uses `vibecap.capture.lighthouse.run_many` (or `lighthouse_many`) if the capture module provides one. Otherwise its built-in fallback runs the pinned Lighthouse CLI live against `final_url`. The live mode is recorded in the output file. Running a11y/best-practices/SEO against the replayed archive (DECISIONS D-007) is not implemented in this module.
