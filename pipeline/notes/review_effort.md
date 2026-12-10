# Adversarial review: build-effort construct and methods docs (2026-12-09)

Scope: `notes/effort.md`, `vibecap/effort/*`, `vibecap/github_effort.py`, `vibecap/discovery/v0.py`,
`vibecap/sample.py`, `samples/*.yaml`, `docs/methodology/*`. Scratch evidence (not in repo):
`<scratchpad>/effrev/gh_verify.json`, `v0/extract.json`, `v0/render*.json`.

## 1. Empirical checks

### GitHub sync identities (10 repos per platform, README-marker search, windows 2025-07..10 and 2026-07..11, authenticated, about 200 core requests)

| Platform | Repos with platform-bot commits | Identity observed | Verdict |
|---|---|---|---|
| Lovable | 8/10 | login `lovable-dev[bot]`, git `gpt-engineer-app[bot]` | confirmed |
| v0 | 3/10 | git email `v0[bot]@users.noreply` (2025); commit search shows login `v0`, git name `v0agent` (2026) | confirmed; the 7 others are user/Vercel-template repos, not missed identities |
| Dyad | 6/10 | `[dyad] ...` under user identity | confirmed |
| Figma Make | 1/10 | `figma[bot]` | confirmed, sync batches |
| Rocket | 2/10 + 2 missed | 2026: login `rocket-new-app[bot]`, git `rocket-dot-new-app[bot]` | **missing identity, fixed** |
| Base44 | 0/10 | none | confirmed: no sync bot |

One commit per prompt: **not** true for Lovable in any era sampled. Substantive bot commits were
1.2–4.6× the distinct edit IDs (e.g. 118 vs 95, 349 vs 97, 1879 vs 405). New non-prompt messages:
`Visual edit in Lovable`, `Save plan in Lovable` (added to the generic list). 3/10 Lovable repos had
the placeholder date `2025-01-01T00:00:00Z` as `first_commit_at`, so `repo_active_days` was ~707
days instead of 164–340 (**fixed**). Most Lovable repos had hundreds to thousands of commits and
were still being committed to on the review day, so ground truth from GitHub is heavily skewed
toward the complex bin and keeps growing after capture.

### v0 `n_user_prompts` against the rendered page (8 random chats from the sitemap; rendered with Playwright, user bubbles and message types compared)

5/8 matched what a reader sees as typed prompts. 3/8 were over-counted:
- `i919WJMWLcP`: 12 → 1. Eleven identical "The preview tab crashed due to a React runtime error…"
  messages have type `message`, not `fix-with-v0`.
- `nSJUHc0vHZA`, `iBbpJ3QKN7B`: 2 → 1. A `timeout-continue` part ("Agent resumed" in the UI) was
  counted as a prompt.
Fixed in `extract_chat` (auto-like messages counted in `n_auto_messages`). Remaining ambiguity:
button replies "Resume"/"Skip" are still counted as prompts. `n_versions` is often far above the
prompt count (95 versions for 2 prompts), so prompts undercount v0 effort from visual/code edits.

## 2. Code fixes made

1. `github_effort.py`: Rocket 2026 identities; `Visual edit in Lovable`/`Save plan in Lovable` treated as
   generic; placeholder-dated template commits left out of dates; new `until=` cut-off; module
   docstring said unknown `[bot]` logins count as platform bots, but the code (correctly) counts them as
   `other_bot`, so the docstring was fixed.
2. `discovery/v0.py`: auto-like `message`s (timeout continuation, canned crash-fix text) are no longer
   prompts; e-mail addresses masked in `prompt_text_first`.
3. `effort/features.py`: `effort_bin(3.5)` returned `None` (gap between integer bins), now fixed; the same
   Lovable noise messages were added there.
4. `sample.py` + `catalog.py`: Figma Make / Rocket-only repos are no longer "ground truth". The
   `effort_calibration` view now exposes `gh_n_lovable_edit_ids`, `gh_n_bot_commits_substantive` and
   `n_prompts_est`. Before, only the raw `n_bot_commits` was exposed, and it overstates prompts 3–10×.
5. `samples/pilot-500.yaml`, `e2e-40.yaml`: the `v0_chats` family matched `"*v0*"`, which also captured
   `gallery:v0_templates`. Now it matches `sitemap:v0_chats` (D-028). No sample had been drawn.

The sampling weights were checked on a synthetic frame of 4,450 apps. Per stratum, Σw = N_h held exactly,
and the strata form a disjoint partition, so the design weights are correct relative to the frame.

## 3. Doc mismatches fixed
- METHODS §5 said "sync-bot commits approximate prompts". Rewritten to match the estimator actually stored
  (D-EFF-4).
- METHODS §3 said "all blank-template apps". Corrected to n=60 (D-024).
- METHODS now covers: requirement exclusions, the lack of nonresponse adjustment, and Kish deff.
- effort.md said the v0 chat turns were "not yet confirmed", and they now are. It also said
  `lovable_commit_effort`/`n_prompt_episodes` is the stored primary estimate. It is not wired in;
  `enrich()` is used.
- effort.md: the GitHub calibration set excludes Figma/Rocket.
- github_legacy.md: identity table updated.

## 4. Open issues (not fixable in code; for the PI)
- **Platform confound.** Plan added in effort.md §5 and METHODS §5: drop identity-only predictors,
  express defaults per platform, z-score within platform, leave-one-platform-out evaluation and a
  platform-only baseline. METHODS states this in the present tense. It is a commitment and has not yet
  been run.
- **v0 chats rarely have a deploy URL.** v0 ground truth therefore mostly cannot calibrate the capture
  proxies.
- **websim.** Ground truth exists only for 1-revision projects, i.e. the lowest bin only.
- **Units differ.** The bins apply to different units per source. Report the bins per source.
- **"Pre-registered" is internal only.** Consider an OSF timestamp before calibration data are opened.
- **Missing for a CHI/CSCW reviewer.** The methods still lack:
  - frame coverage estimates (capture-recapture across channels);
  - inter-rater results (not yet run);
  - the IRB outcome;
  - a statement on storing prompt texts and commit messages. One was added under Personal data.
