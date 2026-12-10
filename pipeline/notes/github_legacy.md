# GitHub, legacy seeds and control group: methods notes

Checked 2026-12-09 (all counts below are from live test runs on that date, scratch DB).
Modules: `vibecap/discovery/github_readme.py`, `vibecap/discovery/legacy.py`,
`vibecap/discovery/controls.py`, `vibecap/github_effort.py`.

GitHub access: REST API v3 (`api.github.com`), authenticated with the lab account's
`gh` token when available (5000 core req/h, 30 search req/min, 10 code-search req/min),
otherwise unauthenticated (60 core/h, 10 search/min). Spacing: >= 1 s between core
requests, >= 2.1 s between searches (6.5 s unauthenticated and for code search).
`api.github.com/robots.txt` and `raw.githubusercontent.com/robots.txt` both return 404
(no robots policy); API use is governed by GitHub's API terms and rate limits, which we
respect (we never wait out more than 75 s; beyond that the run stops gracefully and
records `stopped_rate_limited`). Only public repositories are visible.

**PII.** Every API response passes through `github_effort.scrub_pii` before it is cached
or used: git commit emails become null (except `<x>[bot]@users.noreply.github.com` bot
ids), git author names are dropped (except `[bot]` names and `v0`), and email-like strings
in commit messages (e.g. `Co-authored-by:` trailers) are masked. Stored commit-message
samples also have identity trailers removed. Repo owner logins go only through
`Discovery.author_handle`, which is hashed. The test runs were grepped for emails afterwards: none found.

---

## 1. `github:readme_markers`: repos with platform default README text

**What.** Public, non-fork, non-template repos whose README still contains a platform's
unmodified boilerplate. That boilerplate shows the repo was created or exported by the platform.

| platform | search query (`/search/repositories`) | total hits (checked 2026-12-09) |
|---|---|---|
| lovable | `"Welcome to your Lovable project" in:readme` | 138k (2025-06..12), 19.5k (2026-06..11) |
| v0 | `"Automatically synced with your v0" in:readme` | 17.6k (2025-06..12), 459 (2026-06..11) |
| ai_studio | `"Run and deploy your AI Studio app" in:readme` | ~150k per half-year |
| base44 | `"This app was created automatically by Base44" in:readme`; `"Base44 App" base44 in:readme` | 958 (2025-06..12) |
| figma_make | `"This is a code bundle for" figma in:readme` | 12.7k (2025-06..12) |
| rocket | `"Built with Rocket.new" in:readme` | 2.6k (2025-06..12) |
| dyad | `"Welcome to your Dyad app" in:readme` | 1.7k (2025-06..12) |
| bolt (opt-in) | code search `"bolt-vite-react-ts" path:.bolt` (the `.bolt/config.json` project file) | 228 |

**Listing and ordering.** The search API returns at most 1000 results per query, so each
query is split into `created:` windows. Windows are bisected (down to 1 h) until each has
<= 1000 hits, and the newest window is processed first. Within a window, results come in GitHub
"best match" order (opaque). Platforms are interleaved round-robin, so a `limit`
gives a balanced mix. Every search page is saved raw under `sources/github_readme_markers/<run>/search/`.

**Deploy URL.** `Discovery.url` is the repo `homepage` field, unless the homepage is an
editor/dashboard/social host (lovable.dev, v0.dev, stackblitz, figma.com, github.com, ...).
With `readme_fallback=True`, the README is fetched from raw.githubusercontent.com. The first
link on a known app-hosting suffix (`*.lovable.app`, `*.vercel.app`, `*.netlify.app`,
`*.bolt.host`, ...) is then taken. Custom domains in READMEs are not accepted because they are ambiguous. Platform
links in the README (Lovable project URL, v0 chat URL, AI Studio app URL, Figma Make URL)
are kept in meta.

**Fields.** repo_full_name, repo_id, html_url (repo_url), stars, forks, watchers,
open_issues, repo_created_at, pushed_at, updated_at, language, topics, size_kb, archived,
license, marker query, search window and window total, and deploy_url_source (homepage|readme).
With `enrich=True`, effort fields come from `github_effort` (section 4).

**Test (limit 20, authenticated, README fallback and enrich on).** 70 repos seen, 20 kept,
50 excluded `no_deploy_url`. All 20 deploy URLs came from `homepage`: the README
fallback (50 fetches) found none. Kept hosts were mostly `*.vercel.app`, plus some
netlify and custom domains. Bolt opt-in (limit 8): 12 repos seen, 8 kept (vercel/netlify homepages).

**Yield.** Only about 30% of marker repos expose a deploy URL. Most of these deploy to
Vercel/Netlify themselves rather than to the platform host.

**Biases.** Selects users who (a) connect GitHub, (b) keep the default README, and (c) set a
homepage. That over-represents developers and apps that were exported and then edited or deployed outside the
platform. In the test, only 5 of 20 kept repos had platform-bot commits. The rest had been
exported or pushed by the user, so their GitHub history does not reflect prompting
effort. AI Studio's marker is in every "download/export" README, so it mostly
captures exported code. GitHub search indexing of new repos is incomplete and
best-match order favours repos with more activity.

**Bolt.** There is no Bolt README marker: exports keep the stock Vite README, and
"bolt.new" README mentions (9.3k) are mostly badges/hackathon mentions. Bolt-created repos
are named `sb1-xxxxxxxx`, but their homepage is always `stackblitz.com/edit/sb1-...`
(91/91 in one window), which is an editor, not a deployment. So the name is not usable. The
`.bolt/config.json` code search is reliable, but small: code search is capped at 1000, has no
date qualifier, and only indexes default branches. It is therefore opt-in (`platforms=[..., "bolt"]`)
and documented as a convenience sample.

## 2. `legacy:repo_2025`: seeds from the earlier project version

**Input.** `docs/phase1_research/recoup_urls.csv`: a deduplicated union of every URL from the
2025 to early-2026 scrapes in the old repo (7,871 rows). Only `url_kind in {deployed_app,
deployed_app_custom_domain}` is used. Platform labels are mapped to ids (Lovable and
Lovable(GitHub) -> lovable, Bolt -> bolt, Base44, Meku, Replit; GoogleAIStudio ->
ai_studio). Broken schemes (`https://https:...`) are repaired.

**Bolt moderation filter.** The old Bolt dumps (`bolt_gallery_projects_20260219_083435.json`,
newest first, then `..._20250918_112113.json`) list every gallery *submission* with
`status` (approved/pending/rejected) and `published`. A URL is eligible only if the
newest snapshot that contains it has status=approved AND published=true, which is what the
public gallery shows. Status index over 1,179 URLs: approved+published 345, rejected 539,
pending 294, approved but unpublished 1. Only status, published, id, start_date and the URL fields are read; the dumps'
`author`, `author_email` and `author_social` fields are never read into any output.

**AI Studio.** Bundled demo apps (`ai.studio/apps/bundled/...`) are excluded. In practice
all 37 AI Studio rows are project pages, so none qualify anyway.

**Test (full file).** 7,871 rows -> 2,231 sightings: 1,406 eligible (lovable 349, meku 392,
bolt 340, base44 266, replit 59) and 825 Bolt sightings recorded with
`excluded_reason=bolt_not_approved_in_gallery`. Rows excluded by kind: platform_project_page 2,992
(v0 1,964 chat pages, Bolt 991, AI Studio 37), github_repo 1,597, github_pr 1,000 (Jules),
other 41. There were 11 duplicates by app key.

**Biases.** Collection procedures were ad hoc and varied by date. The data inherits the gallery ordering of the time. It is
heavy on Bolt hackathon submissions. The old v0 data are chat pages, not deployments (left to
the v0 adapter). The 588 Lovable(GitHub) repo rows are not used here. They could be fed
to `github_effort.enrich` later.

**Student HDD.** `legacy.student_hdd` (SOURCE `legacy:student_hdd`) is a stub that raises
NotImplementedError. Its docstring holds the import plan: a read-only inventory with hashes, the same
exclusions, no PII, and sealed copies under `LEGACY_DIR`.

## 3. `control:github_prechatgpt`: human-built control group

**What.** Public, non-fork, non-template JavaScript/TypeScript repos created AND last pushed
before 2022-11-01 (ChatGPT was released 2022-11-30). Their `homepage` must be on
`*.vercel.app`, `*.netlify.app` or `*.github.io`.

**Listing.** GitHub has no homepage qualifier, so there is one repository-search query per stratum
(host suffix x language x creation year 2017–2022, 36 strata), e.g.
`vercel.app in:readme language:TypeScript created:2021-01-01..2021-12-31 pushed:<2022-11-01 fork:false`.
The homepage field is then required to be on that suffix. Results are in best-match order, round-robin across
strata. Excluded: name/description/topics matching template, starter, boilerplate, tutorial,
course, example, docs, library, sdk, plugin, config...; repos over 100 MB; and duplicate deploy hosts.

**Test (limit 50, authenticated).** 273 repos seen, 50 kept. Excluded:
no_homepage_on_allowed_host 146, template_or_library_like 59, fork_or_template 14, too large 3.
Kept: vercel 22, netlify 14, github.io 14; JS 25, TS 25; years 2022:12, 2021:12, 2020:8,
2019–2017: 6 each; 15 with a React signal. Median stars 99, so these are popular repos.

**Biases.** Best match favours popular and starred repos. Many are portfolio/bootcamp
"clone" projects (e.g. Netflix/Apple clones, often tutorial follow-alongs) and occasional
mirrors (e.g. a game re-hosted on github.io). Deployments may have been rebuilt or redeployed
after 2022 from the same frozen code; the live site may also have changed if the
deployment is not tied to the repo. React/Vite is not filterable by search and is only flagged
(`react_signal`, `vite_signal`). A human coder should screen the pilot set.

## 4. `github_effort.enrich(repo)`: build-effort ground truth

**Counting.** `GET /repos/{r}/commits?per_page=100`. The `Link: rel="last"` page gives the
total (`100*(last-1) + len(last page)`). Repos with up to 3 pages are read fully. Larger repos are
estimated from the newest and oldest page, with `commits_complete=False`. Plus `/languages` and
`/git/trees/<sha>?recursive=1` (n_files) when authenticated. Cost: 1–5 core requests per repo.
Everything is cached under `SOURCES_DIR/github_api_cache`.

**Platform sync identities (verified empirically, 2026-12-09, by inspecting all commit authors of 10
repos per platform from two creation windows: 2025-06..12 and 2026-06..11).**

| platform | identity | messages |
|---|---|---|
| Lovable | GitHub login `lovable-dev[bot]`; git author `gpt-engineer-app[bot]` | 2025: one commit per prompt with an edit summary (e.g. "Add Honor Board to Profiles / Implements a per-user ..."). 2026: many interim `Changes` commits, then one completion commit with trailer `X-Lovable-Edit-ID: edt-<uuid>` |
| v0 | git email `v0[bot]@users.noreply` (2025); `vercel[bot]` with git name `v0` (mid-2025); GitHub **User** `v0` (company @vercel, account created 2026-05-20) (2026) | conventional-commit summaries of each generation ("feat: add creation dialogs ..."); `Initialized repository for project <name>` |
| v0 (branch flow) | `vercel[bot]` "Merge pull request #N from <owner>/v0/<branch>" | counted separately as `n_platform_merges`, not as edits |
| Dyad | user's own identity, message prefix `[dyad]` | "[dyad] <summary> - wrote N file(s)" |
| Figma Make | `figma[bot]` | generic "Add/Update files from Figma Make" (sync events, not prompts) |
| Rocket | git author `rocket-new[bot]` (no login, 2025); GitHub login `rocket-new-app[bot]`, git name `rocket-dot-new-app[bot]` (2026; added in review 2026-12-09) | generic "Latest code updated", "Initial commit with README" |
| Base44, AI Studio | none observed (0 bot commits in 10+10 repos) | code is exported/pushed by the user |

Review re-check (2026-12-09, 10 fresh repos per platform, notes/review_effort.md): identities
confirmed for Lovable, v0 (`v0[bot]` noreply in 2025; 2026 commit search shows login `v0` with git
name `v0agent`), Dyad and Figma Make; Rocket's 2026 identity was missing and was added. Lovable
also writes `Visual edit in Lovable` and `Save plan in Lovable` commits, now treated as generic.
Template commits with placeholder dates are now excluded from `repo_active_days`.

Other bots (`dependabot`, `copilot-swe-agent[bot]`, `vercel[bot]` "init", `netlify[bot]`) are
counted as `n_other_bot_commits`.

**Do bot commits correspond to prompts? Evidence.**
- Lovable 2026 (financial-insights-hub, complete history of 162 commits): 153 bot commits, of which 131 are generic
  (almost all interim `Changes`). There are 23 distinct `X-Lovable-Edit-ID`s and 22 non-generic bot commits. Each
  edit-ID commit carries a human-readable summary of a single request ("Moved ticker picker
  to header", "Added auth guard to Ask page"). **So in 2026, raw `n_bot_commits` overstates prompts about 7x.
  Use `n_lovable_edit_ids`.**
- Lovable 2025 (lunar-sphere, 30 commits): 26 bot commits, all with distinct request-like summaries
  ("Change logout button to login when not logged in", "Add 'Use without account' button"),
  and no trailers. Here one commit is about one prompt (`n_bot_commits_substantive` = 25). One
  repo (kecapmaja) has a bot commit whose message is clearly the user's literal reply
  ("Setuju Opsi 2 Apps Script", "Agree to option 2"), which confirms that messages derive from the prompt.
- v0: one commit per generation (ToapaxiL: 173 v0 commits, 57 v0-branch merges). Messages are
  model-written summaries, not the prompt text.
- Dyad: one `[dyad]` commit per assistant turn that wrote files (olitur/BuildSurvey: 84).
- Figma Make and Rocket: bot commits are sync batches, so they are a weak lower bound only.

**Recommended prompt proxy:** Lovable `n_lovable_edit_ids` if > 0, else
`n_bot_commits_substantive`; v0 `n_bot_commits_substantive`; Dyad `n_bot_commits`. Figma Make,
Rocket, Base44 and AI Studio give no reliable ground truth from GitHub.

**Rate-limit behaviour.** `enrich` never raises on rate limits. It returns a partial dict with
`rate_limited=True` and `rate_limit_reset`. Unauthenticated (60/h) it skips the tree and languages calls.
Tested unauthenticated earlier on 2026-12-09 (15 repos) and authenticated (13 + 8 repos, ~30 requests).
