# Build effort: one/few-shot vs complex vibe-coded apps (methods note)

Checked and written 2026-12-09. Code: `vibecap/effort/features.py` (`effort-features-0.1`),
`fingerprint.py` (`fp-0.1`), `templates.py` (`tmpl-0.1`). The version strings are stamped on every
output row. Bump them whenever a rule list changes.

## 1. Construct

**Build effort** is the amount of iterative prompting and manual editing that went into an app
between the platform's starter and the deployed version. It is *not* app quality, and it is not
the "complexity" of the idea. A one-prompt app can be large, because modern builders generate
multi-page apps from one prompt. A 50-prompt app can be a single page.

We measure it in two layers (DESIGN.md):

1. **Ground truth (layer 1).** Prompt or edit counts where a source exposes them. Stored in
   `discoveries.meta_json` under `EFFORT_META_KEYS`.
2. **Proxies (layer 2).** Capture-derived features for every app: one row per capture from
   `compute_features()`, plus template similarity from `TemplateLibrary.similarity()`.
   These are calibrated against layer 1 and validated by human coding.

## 2. How the platforms record iteration (evidence, 2026-12-09)

| Platform | Public trace of iteration | Usable as ground truth? |
|---|---|---|
| **Lovable** | Two-way GitHub sync. Commits are authored by `gpt-engineer-app[bot]`, which GitHub now shows as `lovable-dev[bot]`; see the Lovable docs: <https://docs.lovable.dev/integrations/github>, <https://docs.lovable.dev/integrations/git-sync-overview>. GitHub commit search returned about 20M commits by `gpt-engineer-app[bot]` (unauthenticated `search/commits`, 2026-12-09). | **Yes, for repos that are public** (a minority of apps, see threats). |
| **v0** | Every app is a chat. Public chat pages (`v0.app/sitemap-chats.xml`) embed the active branch's message list in the RSC payload; `discovery/v0.py:extract_chat` counts human-typed prompts (`n_user_prompts`). Template pages show title, author, uses and likes. v0 `robots.txt` allows `*`. | **Yes** (confirmed by the v0 adapter, notes/galleries_b.md; prompt count checked against the rendered chat on 8 chats, notes/review_effort.md). But most public chats expose no deploy URL, so they cannot be joined to a capture. |
| **Bolt** | Version history and chat live inside the private project. Deployed apps carry `bolt.new/badge.js` and `x-powered-by: Bolt.new`. Projects exported to GitHub are manual pushes, with no per-prompt bot. | No public per-prompt trace. |
| **Base44** | Versions are private. Deployed apps expose `@base44/sdk` and a badge only. | No. |
| **Replit** | Agent checkpoints are git commits in the Repl. They are public only if the user pushes them to GitHub, and then they appear as ordinary user commits. | Weak, and only via GitHub. |
| **websim / Figma Make / Rocket / Meku / Readdy** | Gallery pages sometimes show remix lineage (`is_remix_of`). No prompt counts are public. | Remix provenance only. |

### Lovable commit grammar (verified on 5 public repos, about 500 commits)

We inspected public Lovable-synced repos found through GitHub commit search. We read author
*names* and messages only. We did not read emails, and we stripped `Co-authored-by` lines from
the saved sample. The repos fall into three commit regimes.

- **Mid-2025 to about 2026-09.** One AI edit produces:
  - an optional `Work in progress` commit;
  - 1–10 streaming `Changes` commits a few seconds apart;
  - one *summary* commit whose message describes the edit ("Added comment panel & admin")
    and carries a trailer `X-Lovable-Edit-ID: edt-<uuid>`.
- **Late 2026.** Mostly a single descriptive commit per edit. There is no edit-ID trailer and
  fewer `Changes` commits. Sometimes the same summary commit is duplicated a few seconds apart.
  Planning mode adds `Update plan` commits, which contain no code edit.
- **Initialisation.**
  - The first commit, `template: <stack>-<version>` (older repos: `Use tech stack ...`), and
    the `Add project README` commit are authored by the name `Lovable`.
  - These commits carry **placeholder dates**: `2025-01-01T00:00:00Z`, or a single timestamp
    shared by all repos created from the same template (2026-11-26T13:28:58Z in two unrelated
    repos).
  - Non-bot authors are manual edits (GitHub web UI, local IDE, Actions).

**Consequence.** A raw `n_bot_commits` count inflates prompts by about 3–10×. In
`Belden04/watchbox-stream` there were 161 bot commits, 25 distinct edit IDs and 35 summary
episodes. `lovable_commit_effort()` (this module) therefore reports these counts. **It is not
wired into the GitHub adapter:** the stored ground truth comes from `github_effort.enrich()`,
whose prompt estimate is `gh_n_lovable_edit_ids` if > 0, else `gh_n_bot_commits_substantive`
(D-EFF-4; exposed as `effort_calibration.n_prompts_est`). `n_prompt_episodes` is an offline
alternative for re-analysis of the cached commit lists:

- `n_bot_commits`: all bot commits (the DESIGN.md key).
- `n_edit_ids`: distinct `X-Lovable-Edit-ID` values. Exact where present.
- `n_prompt_episodes`: bot commits after dropping noise messages (`Changes`,
  `Work in progress`, `Update plan`) and template commits, and after merging identical
  consecutive messages within 90 s. (Proposed here as the primary estimate; not what the
  pipeline stores, see above.)
- `n_human_commits`.
- `repo_active_days`: computed without template commits, because of their fake dates.

Results on the sample. `n_prompt_episodes` gives a bin for each repo.

| Repo | Bot commits | Edit IDs | Episodes | Human commits | Bin |
|---|---|---|---|---|---|
| kirana-voice-bill-mithra | 4 | – | 3 | 0 | one/few-shot |
| discord-aura-market | 7 | – | 6 | 0 | moderate |
| friendly-hello12 | 13 | – | 12 | 8 | moderate |
| watchbox-stream | 161 | 25 | 35 | 3 | complex |
| pactara | ≥300 (truncated) | 22 | ≥254 | 0 | complex |

Open check (calibration step 1): episodes and prompts are not 1:1.

- A "Try to fix" error-repair turn, a visual edit and a "Revert" each may or may not create an
  episode.
- For a sample of our own Lovable test projects with known prompt logs, measure the
  episode→prompt agreement before treating episodes as ground truth. Use about 10 projects ×
  20 scripted prompts, built under the lab's own account.

### Prior work on operationalising prompt count / iteration

We found no study that operationalises the number of prompts per *deployed* vibe-coded app at
scale.

- **Closest studies:**
  - Chou et al., grounded theory of 20 vibe-coding videos (arXiv:2512.22418). Its 7 live
    sessions contain 254 prompts in about 16 h, roughly 36 prompts per session.
  - Sarkar & Drosos, think-aloud study (arXiv:2506.23253).
  - "From Prompt to Product" (arXiv:2512.18080). It covers 96 prompts → 288 apps on Replit,
    Bolt and Firebase Studio, and is single-prompt by design.
  - A University of Turku thesis analysing one Lovable project: 3,945 commits plus its prompt
    history (utupub.fi).
  - Industry: the EPAM tool comparison (up to 10 refinement iterations), and a Towards AI post
    reporting a median of 78 prompts *per user*.
- **Gap:** none of these links prompt counts to artefact features. So the bins below are
  pre-registered on face validity plus the small evidence above, and are re-examined after
  calibration.

## 3. Pre-registered bins

The bins are applied to the per-app prompt estimate `n_prompts_est` (D-EFF-4): `n_user_prompts`
where the source has it (v0 chats, one-revision websim projects), otherwise Lovable edit IDs or
substantive platform-bot commits from GitHub. The units differ by source (typed prompts, agent
edits, Dyad file-writing turns), so bin distributions and calibration are reported per source.

| Bin | Prompts | Rationale |
|---|---|---|
| one/few-shot | ≤ 3 | Initial generation plus at most two corrections. This matches "one-shot" builder benchmarks (arXiv:2512.18080) and the gallery norm of "made with one prompt". |
| moderate | 4–20 | Several feature additions and fixes, within one or two sittings. |
| complex | > 20 | Sustained iteration. 20 is below the about 36 prompts per live session in Chou et al., so >20 means at least one full working session. |

- **Proposal, as an addition rather than a replacement.** Also report (a) a *strict one-shot*
  indicator (= 1 prompt) and (b) log(1 + prompts) as a continuous outcome. The ≤3 bin pools true
  one-shots with quick fixes, and the analyses of collateral values may care about the
  difference.
- **Sensitivity check.** Report results under cut-points 2/10 and 5/30. Record any change to the
  bins in `docs/methodology/DECISIONS.md` *before* the calibration data are inspected.

## 4. Layer-2 features (`compute_features`)

The function only reads files, so it does not depend on the capture code. Any input may be
missing. A missing input gives `None`, not 0, and is listed in `missing_inputs`.

- **Routes.**
  - `n_routes_links` comes from `links.json` (any key except `external*`) and DOM `<a href>`.
  - `n_routes_bundle` comes from route literals in first-party JS inside the WACZ:
    `path:"/x"`, `<Route path="/x">`, TanStack `createFileRoute("/x")`, `fullPath:"/x"`, and
    Next.js `/_next/static/chunks/app/<route>/page-*.js`.
  - Params are normalised to `:param`, and `*` and asset paths are dropped.
  - `n_internal_routes` is their union.
  - Bundle routes capture pages the crawler never visited. agri-dom: 8 bundle routes vs
    6 linked routes.
- **Size.** These come from `network.jsonl` when present, otherwise from WACZ records.
  - `js_bytes` and `n_js_chunks`: first-party JS only (same eTLD+1).
  - `js_bytes_total`: all JS.
  - `css_bytes`.
  - `n_third_party_hosts`.
- **DOM** (rendered desktop DOM, lexbor parser):
  - `dom_nodes` and `dom_depth` (element nodes).
  - `words_visible`: from `text_desktop.json` if present, otherwise from DOM text minus
    script, style and svg.
  - `n_sections` (section + article), `n_landmarks`, `n_headings`, `n_forms`, `n_inputs`
    (non-hidden), `n_interactive` (a, button, form controls, ARIA widget roles, tabindex ≥ 0)
    and `n_images`.
  - `raw_html_words`: about 0 for client-rendered SPAs.
- **Backend.**
  - `uses_supabase`, `uses_firebase` and `uses_other_backend` (Base44, Convex, Appwrite, Clerk,
    Auth0 and others) come from the hosts the page requested and from SDK strings in its
    bundle.
  - `backend_evidence` records whether a hit came from the network, the bundle or both.
  - We record *presence only*. Keys are never used, and no backend is queried.
- **Auth.** `has_auth_ui` is set by a password input, a sign-in or sign-up button text (in 10
  languages), or an auth route.
- **Defaults left unchanged.**
  - `default_title_unchanged`: "Lovable App", "Vite + React + TS", "v0 App", "Create Next App",
    and others.
  - `title_is_project_slug`: Lovable's newer starter sets `<title>` to the auto project slug,
    for example `agri-savant`.
  - `default_meta_description`: "Lovable Generated Project", "Created with v0", and others.
  - `default_og_image`.
  - `default_favicon`: by sha256 of the favicon bytes in the WACZ. The browsertrix crawl does
    fetch `/favicon.ico`. Known hashes are the Lovable heart icon, served by 3 of 4 sampled
    *.lovable.app apps, and two Vite `vite.svg` revisions. When there are no bytes, the
    fallback uses the href (`/vite.svg`).
  - `placeholder_text` and `placeholder_kinds`: lorem ipsum, "Your Company", John/Jane Doe,
    example.com, 555 phone numbers, "123 Main St", Acme, and starter text such as "Welcome to
    Your Blank App".
  - `platform_badges`: the badge was not removed, which implies the free plan.
  - `n_defaults_unchanged`: a descriptive sum of these flags.
- **Images.**
  - `n_distinct_image_urls` and `n_distinct_images_sources` (hosts).
  - `stock_image_hosts` and `n_stock_images`: Unsplash, Pexels, pravatar, randomuser, picsum,
    placehold.co, DiceBear and others.
  - `n_user_upload_images`: `/lovable-uploads/`, Supabase storage, base44-prod. These indicate
    the creator added their own assets.
- **Domain.** `custom_domain` is true when the host is neither a platform suffix nor a generic
  host (`ids.py`).

### Template similarity (`templates.py`)

- **DOM.** Tag-sequence 4-shingles, from which we report Jaccard (max over templates) and
  64-bit SimHash Hamming distance (min).
- **Screenshot.**
  - 64-bit DCT pHash: Hamming distance, desktop and mobile viewport.
  - Mean absolute difference of 16×16 grey thumbnails.
  - A low-contrast flag.
- **Fixture check:**
  - A one-prompt-style edit of the blank Lovable starter (new text and background colour) has
    DOM Jaccard 1.0 and thumbnail MAD 0.014.
  - Real apps have Jaccard 0.01–0.02.
  - pHash is unreliable on near-blank pages: the edited starter was 28/64 from the blank. So
    for blank starters the DOM measures carry the comparison, and pHash is mainly for gallery
    templates and remixes.
- **Source of templates.** Template captures are capture dirs with `meta.is_template=true`. They
  should come from:
  1. each platform's blank starter, built once under a lab account and published;
  2. gallery templates that apps are remixed from.

### Platform fingerprints (`fingerprint.py`)

- **Rules.** Transparent weighted regex rules.
  - Weight 3: platform-specific artefact.
  - Weight 2: removable template residue.
  - Weight 1: weak.
  - Decision: score ≥ 3 and a margin ≥ 2. Otherwise the result is `None` with the evidence
    listed.
- **Verified live on 2026-12-09:**
  - Lovable: `#lovable-badge`, the `/__l5e/` events runtime, the `Lovable Generated Project`
    description, the `lovable.dev/opengraph-image` og:image, and `/lovable-uploads/`.
  - Bolt: `bolt.new/badge.js` and `x-powered-by: Bolt.new`.
  - Base44: `data-platform-url=app.base44.com`, `/api/frontend-config.js`, and
    `base44-runtime`.
  - Replit: `replit-dev-banner.js`.
- **Not verified on a live app** (taken from template defaults): v0 `<meta name="generator"
  content="v0.app">` and "Created with v0", and the rules for websim, Readdy, Rocket, Meku,
  Anything, Emergent, Tempo, Mocha, Floot and Horizons.
- **Unresolved by design.** A Vite SPA on Netlify or Vercel with no residue stays
  `None`. Many Bolt exports, and Lovable apps redeployed elsewhere, look like this.

## 5. Calibration plan (layer 2 → layer 1)

1. **Ground-truth set.**
   - All pilot apps with a public platform-synced repo (Lovable, v0, Dyad; not Figma Make or
     Rocket, whose bot commits are sync batches). The GitHub adapter links an app URL to a
     repo through the repo homepage field or README, and then records the
     `github_effort.enrich()` output (`effort_meta`).
   - v0 chats with visible turns.
   - Our own scripted builds (§2).
   - Target: ≥ 300 apps with ground truth, ≥ 50 per bin. Oversample from GitHub if a bin is
     thin.
2. **Model.**
   - Primary: ordinal logistic regression (3 bins) on log-transformed size features, the
     route count, `n_defaults_unchanged`, template similarity, backend and auth flags and
     platform.
   - Secondary: gradient boosting (sklearn `HistGradientBoostingClassifier`) and a regressor on
     log(1 + prompts).
   - Use 5-fold CV, grouped by author hash so the same creator is not in train and test.
   - Report macro-F1, balanced accuracy, the confusion matrix, Spearman ρ for the continuous
     model, and per-platform performance.
   - Lovable is the only rich training platform. We report transfer to other platforms
     separately on the small v0 and scripted sets, and do not assume it.
   - **Platform confound.** Many proxies encode platform identity: `platform_badges`,
     `default_title_kind`, `title_is_project_slug` and the Lovable-heart `default_favicon`
     (Lovable only), `n_user_upload_images` (`/lovable-uploads/`), `uses_supabase` (Lovable
     Cloud), `on_platform_host`/`host`. With ground truth almost only from Lovable and v0, a
     model can learn "platform" instead of "effort", and `n_defaults_unchanged` is lower on
     platforms whose defaults we do not know yet, which reads as more effort. Mitigations:
     (a) platform is a covariate and the identity-only fields (`host`, `platform_badges` as a
     string, `default_title_kind`) are excluded from the predictors; (b) defaults are
     expressed as a share of the defaults checkable for that platform; (c) size features are
     z-scored within platform; (d) report leave-one-platform-out performance and a
     platform-only baseline model, and claim nothing a proxy model adds over the baseline
     unless it beats it.
3. **Use.** Predicted bin probabilities are an analysis covariate. Bins are
   assigned only where max p ≥ 0.6, and the rest stay "uncertain". Report the analyses with and
   without the uncertain apps.

## 6. Human validation plan

- **Sample.** About 200 apps, stratified by platform × predicted bin × source channel, with
  ≥ 30 from the ground-truth set to check coders against the truth.
- **Coders.** Two trained coders, blind to the model output and the platform where feasible.
  They browse the archived WACZ, not the live site.
- **Codebook.** Coders give an ordinal effort judgement (one/few-shot, moderate, complex),
  with anchors: starter residue, number of distinct functional features, custom content and
  assets, and visual polish. They also give a free-text rationale.
- **Agreement.** Krippendorff's α (ordinal), with a target of ≥ 0.667 and ≥ 0.80 preferred.
  Coders do a pilot round of 30 apps first, and the codebook is revised before the main round.
  Disagreements are adjudicated by a third person.
- **Reporting.** Model vs human (weighted κ), and humans vs ground truth.

## 7. Threats to validity

- **Selection.** GitHub sync exists only for exported, *public* repos, which are a minority.
  Those creators are likely more technical and more iterative. In the review sample (10 Lovable
  README-marker repos) 8 had bot commits and most had hundreds to thousands of commits, so
  ground truth is heavily biased toward the complex bin. The sample design weights
  (`sample.py`, N_h/n_h) correct for sampling within the discovered frame only; they do not
  correct this self-selection into public sync, which must be handled in the calibration
  (per-source models, reporting the bin mix of the ground-truth set).
- **websim.** `n_user_prompts=1` is set only when `n_revisions == 1`, so websim contributes
  ground truth only to the lowest bin (selection on the outcome). Use websim `n_revisions` as
  an upper bound, not as a calibration label for the other bins.
- **Temporal alignment.** Repos keep receiving commits after discovery and capture (several
  review repos had commits on the review day). `enrich(..., until=<capture time>)` restricts the
  count to the captured state.
- **v0 auto messages.** v0 inserts messages of type `message` for the user (timeout
  continuations; the canned "The preview tab crashed…" fix text, up to 11 per chat). These are
  now counted as auto messages, not prompts (D-EFF-4). Button replies such as "Resume" and
  "Skip" are still counted as prompts. v0 `n_versions` is often far above the prompt count
  (e.g. 95 versions for 2 prompts) because visual and code edits create versions without a
  prompt; report it as a second effort signal.
- **A bot commit is not a prompt.** Streaming `Changes` commits, planning-mode commits
  (`Update plan`, `Save plan in Lovable`), `Visual edit in Lovable` commits,
  auto-fix ("Try to fix") turns, visual edits and reverts all break the mapping. The commit
  grammar also changed over time (§2), so we stratify by era. Chat-mode prompts make no commit
  and are invisible.
- **Squash and rewrite.** Users can squash or force-push, start a new repo, or copy the code
  between projects. These make the history shorter than the true effort.
- **Manual editing.** Human commits and local IDE work count as effort, but not as prompts. We
  report them separately (`n_human_commits`).
- **Templates and remixes.** A remixed gallery template looks complex after zero prompts. Both
  the proxies and the commit counts are affected, because a remix copies files. We record
  `is_remix_of`, and include gallery templates in the template library so that high template
  similarity flags such apps.
- **Generation verbosity.** Newer models produce larger apps from one prompt, so size features
  drift over time. Include the creation date or the commit era as a covariate.
- **Capture limits.** The capture covers 6 pages and skips content behind a login wall. Bundle
  route extraction finds code-split routes only if their chunk names or route tables are in the
  captured JS. Lazy chunks are missed when they were not loaded.
- **Defaults lists are incomplete.** Defaults are learned from template captures
  (`learn_template_defaults`). Every list change bumps `FEATURES_VERSION`.

## 8. Tests and artefacts (scratch, not in the repo)

- `.../scratchpad/build/effort/fixture/` holds the test fixtures:
  - Fake capture dirs built with Playwright from 3 live Lovable apps: agri-dom,
    aga-city-gateway and agent-haven-cloud.
  - A synthetic blank Lovable starter (`is_template`) and a one-edit variant. The synthetic
    starter reproduces the starter's title, meta and "Welcome to Your Blank App" text. It is
    not a real platform capture.
  - `agri-dom-btx`, which has a **real browsertrix 1.15.5 WACZ**.
  - `lovable_commits_sample.json`: names, messages and dates only.
- `test_effort.py` contains 9 tests, and all pass.

## 9. Robots and politeness for this work

- **Robots.txt.** GitHub API: unauthenticated, about 50 requests. v0 `robots.txt`: allows `*`.
  lovable.dev disallows `/auth`, `/@*` and some template query URLs. bolt.new disallows `/~`
  and `/hosting`.
- **Fixture pages.** These were fetched once each, at 1 request per second or slower. Deployed
  Lovable apps serve a permissive default `robots.txt`.
- **Not done.** No logins and no form submissions. Supabase was detected by hostname only: no
  backend was queried and no keys were read.
