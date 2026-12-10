# vibecap: pipeline design contract

This contract is binding for every module. The core files `config.py`, `ids.py`, `state.py`, `provenance.py` and `discovery/base.py` are already written. Do not change their public interfaces; extend them only if necessary, and say so in your report.

## Environment
- **Python:** 3.12 venv at `pipeline/.venv`. Run with `pipeline/.venv/bin/python`. Add dependencies to `pyproject.toml`, then run `~/.local/bin/uv pip install --python .venv/bin/python -e .`.
- **Tools in `~/.local/bin`:** node 22, npx, docker (colima context), gh (not authenticated yet; unauthenticated GitHub API = 60 req/h core, 10 req/min search). Prepend `$HOME/.local/bin` to `PATH`.
- **Node tools:** `pipeline/node_modules`, with lighthouse 13.7.0 (`pipeline/node_modules/.bin/lighthouse`) and axe-core 4.14.1 (`pipeline/node_modules/axe-core/axe.min.js`).
- **Playwright:** Chromium 145 (playwright 1.58).
- **browsertrix:** `webrecorder/browsertrix-crawler:1.15.5`, pulled and working. Colima mounts `/Volumes/VibeArchive` and `$HOME` into the VM, so bind-mounting these paths works.
- **Data and state:** data goes to `config.ARCHIVE_ROOT` (`/Volumes/VibeArchive/vibe-dataset`, encrypted APFS). State goes to `config.STATE_DB` on the SSD.
- **When TESTING, use throwaway paths:** set `VIBECAP_ARCHIVE=<scratch>/archive` and `VIBECAP_WORK=<scratch>/work`. Production runs are started by the lead only.

## Discovery
See the docstring in `discovery/base.py`. One module per source in `vibecap/discovery/<name>.py`, registered in `vibecap/discovery/registry.py` (dict `SOURCES: name -> module`).

## Capture: output layout per capture
`CAPTURES_DIR/platform=<platform or unknown>/<app_id[:2]>/<app_id>/<capture_id>/`

| Path | Content |
|---|---|
| `capture.wacz` | browsertrix WACZ: entry page plus up to 5 same-origin priority pages. Includes browsertrix screenshots and text |
| `meta.json` | capture_id, app_id, url, final_url, status, status_detail, http_status, started_at, finished_at, n_pages, pages[], tool_versions{}, config_hash, protocol_version, user_agent, viewport list, vantage, errors[] |
| `derived/raw.html` | Pre-JS HTML response of the entry URL |
| `derived/dom_desktop.html.zst`, `dom_mobile.html.zst` | Rendered DOM after settle |
| `derived/dom_desktop_t15.html.zst` | Second DOM snapshot, 15 s later (timers, rotating content) |
| `derived/dom_jsoff.html.zst` | Render with JavaScript disabled |
| `derived/shot_desktop_viewport.png`, `shot_mobile_viewport.png` | Lossless above-the-fold screenshots |
| `derived/shot_desktop_full.webp`, `shot_mobile_full.webp` | Full-page screenshots (cap 16000 px height) |
| `derived/shot_jsoff_viewport.png` | JS-off screenshot |
| `derived/text_desktop.json` | Visible text blocks: {text, tag, path, bbox, font_size, font_weight, color, bg} |
| `derived/a11y_desktop.json.zst` | Full accessibility tree via CDP `Accessibility.getFullAXTree` |
| `derived/axe_desktop.json`, `axe_mobile.json` | axe-core results, all rules, WCAG 2.2 A/AA tags recorded |
| `derived/forms.json` | Every form and standalone input: name, id, type, label (computed), placeholder, required, pattern, autocomplete, options (select / radio / checkbox groups; custom comboboxes opened by click and listed), default/checked state, visibility |
| `derived/styles.json` | Computed styles of body, h1–h3, p, a, button, nav, header, footer, input; `:root` custom properties; `document.fonts` loaded faces; top colours by painted area (from screenshot) |
| `derived/links.json` | Internal links, routes, nav items; external links |
| `derived/network.jsonl.zst` | One request per line: url, method, resource_type, status, mime, encoded_bytes, decoded_bytes, from_cache, initiator, timing, third_party flag, response headers (security/cache-relevant) |
| `derived/har.json.zst` | Playwright HAR with content omitted |
| `derived/skipped_media.jsonl` | Every blocked or aborted media request: url, mime (if known), reason, content-length (from HEAD if cheap) |
| `derived/cookies.json` | Cookies before any interaction: name, domain, path, expires, httpOnly, secure, sameSite, value_length (NOT values) |
| `derived/storage.json` | localStorage / sessionStorage keys and value lengths only |
| `derived/console.jsonl` | Console messages and page errors |
| `derived/consent.json` | Banner detected? selectors, button texts, accept/reject area ratio, screenshot paths |
| `derived/fingerprints.json` | Platform and stack signals (generator meta, badges, platform scripts, framework, backend such as supabase/firebase, analytics) |
| `derived/lighthouse_desktop.json.zst`, `lighthouse_mobile.json.zst` | Optional separate step. Categories run and mode (live/replay) recorded inside |

**Capture status vocabulary (`captures.status`):**
- `ok`
- `partial`: some steps failed
- `dead`: DNS failure, 404/410, or a platform "not found" or "unpublished" placeholder
- `login_wall`
- `blocked`: bot challenge or CAPTCHA
- `not_frontend`: the main document is not HTML (JSON, XML, plain text): a back-end endpoint, excluded by IC2 (`docs/methodology/INCLUSION.md`)
- `error`: our failure

Every non-ok status keeps whatever evidence was captured (status code, screenshot, raw HTML).

**Live vs archive.** browsertrix writes the WACZ, then the Playwright instrumentation visits the same live URL immediately afterwards. That makes two visits, seconds apart, and the methods section says so. Live-only measures (console, cookies, HAR timings, screenshots) come from the instrumentation pass.

## Build effort: one/few-shot vs complex
The construct is *build effort*: how much iterative prompting and editing went into an app. It has two layers.

1. **Ground truth, where a source exposes it** (`discoveries.meta_json`, keys in `EFFORT_META_KEYS`):
   - v0 chats: `n_user_prompts`, `prompt_text_first`
   - GitHub repos synced by the platform: `n_bot_commits`. For Lovable each sync commit roughly corresponds to one prompt or edit; verify this empirically. Also `n_human_commits` and `repo_active_days`
   - Gallery remix/template provenance
2. **Proxy features from the capture, for all apps** (`vibecap/effort/features.py` produces one row per capture):
   - number of routes and pages;
   - JS bytes and number of chunks;
   - DOM node count and depth;
   - visible word count;
   - distinct sections, forms, inputs and interactive elements;
   - backend use (supabase/firebase/API requests), auth UI present;
   - default boilerplate left unchanged: title "Lovable App", "Vite + React + TS", default favicon, default meta description, placeholder/lorem text;
   - custom domain;
   - similarity of DOM and screenshot to that platform's blank template.

**Analysis (pilot, then Phase 2).**
- Calibrate a model from layer 2 to layer 1 on the subset that has ground truth.
- Report bins: one/few-shot (≤3 prompts), moderate (4–20), complex (>20). The thresholds are pre-registered in `docs/methodology/DECISIONS.md`.
- Validate with a human-coded sample.

## Methods documentation (for the paper)
- Every command runs inside `provenance.run(...)`, which records params, counts, exclusion reasons, git commit and config hash.
- `vibecap report methods` generates `docs/methodology/generated/` from the runs table, the apps table and the captures table. It produces flow-diagram (PRISMA-style) counts per stage and source, a sources table, tool versions and date ranges.
- Human-written rationale goes in `docs/methodology/DECISIONS.md`, a dated decision log. Each source is described in `docs/methodology/SOURCES.md`.
